"""Совместимое имя. Реализация — gRPC-клиенты, HTTP-заглушки удалены."""

from graphql_api.clients.grpc_clients import build_clients

__all__ = ["build_clients"]
