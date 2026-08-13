package main

import (
	"context"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/prometheus/client_golang/prometheus"
	"github.com/prometheus/client_golang/prometheus/collectors"

	"reviewapi/internal/auth"
	"reviewapi/internal/httpapi"
	"reviewapi/internal/store"
	"reviewapi/webui"
)

func main() {
	log := slog.New(slog.NewJSONHandler(os.Stdout, nil))
	ctx, cancel := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer cancel()

	dsn := getenv("FUSION_DSN", "postgresql://fusion:fusion@postgres:5432/fusion")
	jwks := getenv("KEYCLOAK_JWKS_URL", "http://keycloak:8080/realms/torch/protocol/openid-connect/certs")
	issuer := getenv("KEYCLOAK_ISSUER", "http://localhost:8082/realms/torch")
	addr := getenv("HTTP_ADDR", ":8080")

	st, err := store.New(ctx, dsn)
	if err != nil {
		log.Error("postgres", "err", err)
		os.Exit(1)
	}
	defer st.Close()

	var verifier auth.Verifier
	for i := 0; i < 30; i++ {
		verifier, err = auth.NewJWKSVerifier(ctx, jwks, issuer)
		if err == nil {
			break
		}
		log.Info("waiting for keycloak jwks", "err", err)
		time.Sleep(2 * time.Second)
	}
	if err != nil {
		log.Error("jwks", "err", err)
		os.Exit(1)
	}

	reg := prometheus.NewRegistry()
	reg.MustRegister(collectors.NewGoCollector())
	reg.MustRegister(collectors.NewProcessCollector(collectors.ProcessCollectorOpts{}))

	counts := prometheus.NewGaugeVec(prometheus.GaugeOpts{
		Name: "fusion_events",
		Help: "Event counts by workflow status",
	}, []string{"status"})
	reg.MustRegister(counts)
	go pollCounts(ctx, st, counts, log)

	srv := httpapi.New(st, verifier, log, reg).WithUI(webui.Dist)
	httpServer := &http.Server{
		Addr:              addr,
		Handler:           srv.Handler(reg),
		ReadHeaderTimeout: 5 * time.Second,
	}

	go func() {
		log.Info("listening", "addr", addr)
		if err := httpServer.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			log.Error("http", "err", err)
			cancel()
		}
	}()

	<-ctx.Done()
	shutdownCtx, shutdownCancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer shutdownCancel()
	_ = httpServer.Shutdown(shutdownCtx)
}

func pollCounts(ctx context.Context, st *store.Store, gauges *prometheus.GaugeVec, log *slog.Logger) {
	ticker := time.NewTicker(15 * time.Second)
	defer ticker.Stop()
	update := func() {
		c, err := st.Counts(ctx)
		if err != nil {
			log.Debug("counts", "err", err)
			return
		}
		gauges.WithLabelValues("quarantined").Set(float64(c.Quarantined))
		gauges.WithLabelValues("pending_review").Set(float64(c.PendingReview))
		gauges.WithLabelValues("promoted").Set(float64(c.Promoted))
	}
	update()
	for {
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
			update()
		}
	}
}

func getenv(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}
