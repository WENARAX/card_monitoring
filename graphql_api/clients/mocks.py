"""Прежнее имя модуля. Клиенты теперь вызывают сервисы по gRPC."""

from graphql_api.clients.grpc_clients import build_clients

__all__ = ["build_clients"]
