FROM golang:1.26-bookworm AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -o /server ./cmd/server

FROM alpine:3.21
RUN apk add --no-cache ca-certificates wget
COPY --from=build /server /server
COPY data.json /data.json
EXPOSE 8080
ENTRYPOINT ["/server", "-data", "/data.json", "-rate", "5"]
