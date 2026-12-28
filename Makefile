PYTHON ?= python3
export HOST
.PHONY: init up stop ps restart tls-reload test
init stop ps tls-reload:
	$(PYTHON) -B -m deploy.local $@

up restart:
	$(PYTHON) -B -m deploy.local $@
	$(PYTHON) -B -m deploy.realm

.PHONY: reconcile demo users
reconcile:
	$(PYTHON) -B -m deploy.realm

demo users:
	$(PYTHON) -B -m deploy.accounts $@

test:
	$(PYTHON) -B -m unittest discover -s tests -v

.PHONY: acceptance
acceptance:
	$(PYTHON) -B -m unittest discover -s tests -p acceptance.py -v
