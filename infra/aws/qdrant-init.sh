#!/bin/bash
set -euo pipefail
# The data disk is attached after the instance boots.
until [ -e /dev/sdf ]; do sleep 2; done
blkid /dev/sdf || mkfs.xfs /dev/sdf
mkdir -p /data
echo "UUID=$(blkid -s UUID -o value /dev/sdf) /data xfs defaults,nofail 0 2" >> /etc/fstab
mount /data

dnf install -y docker
systemctl enable --now docker
umask 077
echo "QDRANT__SERVICE__API_KEY=$(aws secretsmanager get-secret-value --region '${region}' --secret-id '${secret_id}' --query SecretString --output text)" > /etc/qdrant.env
docker run -d --name qdrant --restart always --env-file /etc/qdrant.env -p 6333:6333 -v /data:/qdrant/storage qdrant/qdrant:v1.12.4
