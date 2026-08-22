UV ?= uv
UV_CACHE_DIR ?= /tmp/libreplot-uv-cache
VERSION ?=

.PHONY: oxt test

oxt:
	UV_CACHE_DIR="$(UV_CACHE_DIR)" $(UV) run build_tools/build_oxt.py $(if $(VERSION),--version "$(VERSION)",)

test:
	UV_CACHE_DIR="$(UV_CACHE_DIR)" $(UV) run -m unittest discover -s build_tools -p "test_*.py" -v
