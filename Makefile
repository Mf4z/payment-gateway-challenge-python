.PHONY: install
install:
	@poetry install

.PHONY: install-venv
install-venv:
	python3 -m venv .venv && .venv/bin/pip install -r requirements.txt


.PHONY: run
run:
	@poetry run python main.py

.PHONY: run-venv
run-venv:
	python main.py

.PHONY: test
test: 
	@poetry run python -m pytest -vv

.PHONY: test-venv
test-venv:
	python -m pytest -vv