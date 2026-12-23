PYTHON ?= python3
APP ?= chacha_quarter_round

.PHONY: all lint test wave experiments synth data clean
all: lint test synth

lint:
	verilator --lint-only -Wall -Irtl rtl/*.sv --top flex_imc_top

test:
	$(PYTHON) -m pytest -q -n auto tests

wave:            ## run one example program (APP=...) and write build/wave.vcd
	cd model && $(PYTHON) demo.py $(APP)

experiments:     ## regenerate results/
	cd model && $(PYTHON) experiments.py

synth:
	yosys -q syn/synth.ys && cat results/synth_stats.txt

data:            ## re-run the SPICE sensing study (needs ngspice, about 30 s)
	test -d spice/models/sky130 || ./spice/fetch_models.sh
	$(PYTHON) spice/sense_margin.py

clean:
	rm -rf build .pytest_cache model/__pycache__ tests/__pycache__ spice/__pycache__
