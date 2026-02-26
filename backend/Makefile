# Variáveis
IMAGE_NAME=agente-backend
VERSION=v1
CONTAINER_NAME=agente-teste
PORT_HOST=8080
PORT_CONTAINER=8000

.PHONY: build run stop clean restart logs status

build:
	docker build -t $(IMAGE_NAME):$(VERSION) .

run:
	docker run -d \
		--name $(CONTAINER_NAME) \
		-p $(PORT_HOST):$(PORT_CONTAINER) \
		--env-file .env \
		--restart unless-stopped \
		$(IMAGE_NAME):$(VERSION)

stop:
	docker stop $(CONTAINER_NAME) || true
	docker rm $(CONTAINER_NAME) || true

clean: stop
	docker rmi $(IMAGE_NAME):$(VERSION) || true

restart: stop run

logs:
	docker logs -f $(CONTAINER_NAME)

status:
	docker ps -a | grep $(CONTAINER_NAME)