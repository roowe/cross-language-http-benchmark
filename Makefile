PYTHON ?= python3

.PHONY: test-runner build smoke benchmark

test-runner:
	$(PYTHON) -m unittest discover -s bench -p 'test_*.py'

build:
	$(PYTHON) -m bench.runner build

smoke:
	$(PYTHON) -m bench.runner smoke

benchmark:
	$(PYTHON) -m bench.runner run
