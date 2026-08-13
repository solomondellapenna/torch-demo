package webui

import "embed"

// Dist is the Vite production build, copied here by the API image build.
//
//go:embed all:dist
var Dist embed.FS
