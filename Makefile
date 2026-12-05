PYTHON ?= python3

.PHONY: check compile lint test

check: lint test

compile:
	$(PYTHON) -m py_compile claude-update

lint: compile
	ruff check .
	shellcheck -S info install.sh uninstall.sh
	bash -n install.sh uninstall.sh

test: compile
	$(PYTHON) -m unittest discover -s tests -v
