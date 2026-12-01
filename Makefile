VERSION ?= 26.04
VM := testlab/vm.sh

.PHONY: help createTestlabVM openTestlabVM destroyTestlabVM purgeTestlab test

help:
	@echo "make createTestlabVM [VERSION=26.04]  scarica/verifica la ISO, crea la VM e avvia la live"
	@echo "make openTestlabVM                    avvia il sistema installato nella VM"
	@echo "make destroyTestlabVM                 cancella disco e NVRAM della VM (la ISO resta)"
	@echo "make purgeTestlab                     cancella tutto, ISO compresa"
	@echo "make test                             test unitari"

createTestlabVM:
	$(VM) install $(VERSION)

openTestlabVM:
	$(VM) boot

destroyTestlabVM:
	$(VM) reset

purgeTestlab:
	$(VM) clean

test:
	python3 -B -m unittest
