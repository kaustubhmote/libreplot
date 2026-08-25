UV ?= uv
UV_CACHE_DIR ?= /tmp/libreplot-uv-cache
VERSION ?=
LO_APPIMAGE ?=
LO_TEST_TIMEOUT ?= 90
KEEP_LO_TEST_ARTIFACTS ?= 0
LO_TEST_VISIBLE ?= 0
LO_TEST_PYTHON ?=

.PHONY: oxt test integration-test integration-test-all

oxt:
	UV_CACHE_DIR="$(UV_CACHE_DIR)" $(UV) run build/build_oxt.py $(if $(VERSION),--version "$(VERSION)",)

test:
	UV_CACHE_DIR="$(UV_CACHE_DIR)" $(UV) run -m unittest discover -s tests -p "test_*.py" -v

integration-test:
	@test -n "$(LO_APPIMAGE)" || { echo "set LO_APPIMAGE to a LibreOffice AppImage" >&2; exit 2; }
	UV_CACHE_DIR="$(UV_CACHE_DIR)" $(UV) run $(if $(LO_TEST_PYTHON),,--with matplotlib) tests/run_lo_integration.py --appimage "$(LO_APPIMAGE)" --timeout "$(LO_TEST_TIMEOUT)" $(if $(LO_TEST_PYTHON),--plot-python "$(LO_TEST_PYTHON)",) $(if $(filter 1 true yes,$(KEEP_LO_TEST_ARTIFACTS)),--keep-artifacts,) $(if $(filter 1 true yes,$(LO_TEST_VISIBLE)),--visible,)

integration-test-all:
	@set -eu; set -- build/appimages/*.AppImage; test -e "$$1" || { echo "no AppImages found in build/appimages" >&2; exit 2; }; for appimage in "$$@"; do $(MAKE) --no-print-directory integration-test LO_APPIMAGE="$$appimage"; done
