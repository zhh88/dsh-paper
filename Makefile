# dsh-paper — common tasks. No third-party tools required.
PY ?= python

.DEFAULT_GOAL := help
.PHONY: help test demo audit money package verify report site all clean

help:  ## show this help
	@echo "dsh-paper targets:"
	@echo "  make test      run the offline unit tests"
	@echo "  make demo      structural check of every example"
	@echo "  make audit     numeric provenance audit for every example"
	@echo "  make money     cost and break-even units (use: make money RATE=50)"
	@echo "  make package   build the sellable bundle into dist/ (use: make package PLATFORM=creem)"
	@echo "  make verify    run the four gates for the nexus example"
	@echo "  make report    print the flywheel state of that paper"
	@echo "  make site      build and verify the static site"
	@echo "  make all       test + demo + verify + report + site"

test:  ## offline unit tests
	$(PY) -m unittest discover -s tests -v

demo:  ## structural acceptance for every example
	$(PY) -m dshpaper check --topic examples/vio-fusion
	$(PY) -m dshpaper check --topic examples/nexus-mesh-diffusion
	$(PY) -m dshpaper check --topic examples/sparse-to-complete

audit:  ## do the numbers in the articles exist in the sources?
	$(PY) -m dshpaper audit --all

# Your hour is worth whatever you could earn elsewhere; there is no sane default.
RATE ?= 0
money:  ## cost per article and units to break even at $9/$19/$49
	$(PY) -m dshpaper audit --all --hourly-rate $(RATE)

demand:  ## gate 0: demand evidence — unverified topics cannot be sold
	$(PY) -m dshpaper demand --all

demand-funnel:  ## content → reach → pain → purchase (the blog/SEO view)
	$(PY) -m dshpaper demand --all --funnel

BUILD ?= products/siggraph-2026-repro-kit.json
PLATFORM ?= gumroad
package:  ## build the sellable bundle: articles + repro + evidence receipts
	$(PY) -m dshpaper package --bundle $(BUILD) --platform $(PLATFORM)

PUID ?= 2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54
MANIFEST ?= examples/nexus-mesh-diffusion/paper-manifest.json

verify:  ## four deterministic gates + write to the flywheel
	$(PY) -m dshpaper init
	$(PY) -m dshpaper verify \
		--manifest $(MANIFEST) \
		--evidence-dir agent/state/evidence/$(PUID) \
		--artifacts-dir agent/state/artifacts/$(PUID) \
		--gate-report agent/state/gate_results/$(PUID).json \
		--register

report:  ## print the paper_uid chain state
	$(PY) -m dshpaper flywheel report --paper-uid $(PUID)

site:  ## build and verify site/public
	$(PY) -m dshpaper site build --site-root site --base-url "https://zhh88.github.io/dsh-paper"
	$(PY) -m dshpaper site verify --site-root site

all: test demand demo audit verify report site

clean:  ## remove build output and caches (keeps data/flywheel.db)
	rm -rf site/public
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	find . -type d -name '*.egg-info' -prune -exec rm -rf {} +
