import logging

# httpx registra cada URL completa en INFO, y la de un webhook puede llevar un secreto en la ruta.
logging.getLogger("httpx").setLevel(logging.WARNING)
