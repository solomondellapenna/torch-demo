package main

import (
	"flag"
	"log"
	"log/slog"
	"os"

	"simulator/internal/server"
)

func main() {
	verbose := flag.Bool("verbose", false, "enable debug logging")
	dataPath := flag.String("data", "data.json", "path to events JSON file")
	rps := flag.Float64("rate", 5, "max requests per second (0 to disable)")
	flag.Parse()

	level := slog.LevelInfo
	if *verbose {
		level = slog.LevelDebug
	}
	logger := slog.New(slog.NewTextHandler(os.Stdout, &slog.HandlerOptions{
		Level: level,
	}))

	srv, err := server.New(*dataPath, logger, *rps)
	if err != nil {
		log.Fatal(err)
	}
	if err := srv.Run(); err != nil {
		log.Fatal(err)
	}
}
