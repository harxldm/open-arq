# Despliegue en AWS EC2

El servidor de producción corre el mismo `docker-compose.yml` de este repositorio.

| Recurso | Valor |
|---|---|
| Instancia | EC2 Ubuntu 24.04, 2 vCPU, 4 GB RAM, 30 GB disco |
| Red | Solo el puerto 22 (SSH) abierto; el bot usa long polling y la API escucha solo en `127.0.0.1` |
| Carpeta | `~/open-arq` (clon de este repositorio) |

## Instalación (una sola vez)

```bash
sudo apt-get update && sudo apt-get install -y docker.io docker-compose-v2
sudo systemctl enable --now docker
git clone https://github.com/harxldm/open-arq.git ~/open-arq
cd ~/open-arq
cp bot/.env.example bot/.env && nano bot/.env    # token y usuarios autorizados
sudo docker compose up -d --build                 # la 1.ª vez descarga el modelo (1,9 GB)
```

Los contenedores tienen `restart: unless-stopped`: si el servidor se reinicia, vuelven a arrancar solos.

## Actualizar tras un cambio en GitHub

```bash
cd ~/open-arq && git pull && sudo docker compose up -d --build
```

## Operación

```bash
sudo docker compose ps                 # estado de los servicios
sudo docker compose logs -f bot api    # logs en vivo
sudo docker compose restart bot        # reiniciar un servicio
```

Los votos 👍/👎 viven en el volumen `open-arq_bot-data` (`feedback.db`), y el modelo en `open-arq_ollama-data`; ambos sobreviven a reconstrucciones de las imágenes.
