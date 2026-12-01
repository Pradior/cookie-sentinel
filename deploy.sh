#!/bin/sh
# 绿联 NAS / 通用 Linux 一键部署脚本
# 用法：在项目目录执行  sh deploy.sh

set -e

echo "==> 1/6 检查 Docker"
if ! command -v docker >/dev/null 2>&1; then
  echo "错误：未找到 docker，请先在应用中心安装 Docker 应用"
  exit 1
fi
docker compose version >/dev/null 2>&1 || { echo "错误：docker compose 不可用"; exit 1; }

echo "==> 2/6 检测架构"
ARCH=$(uname -m)
case "$ARCH" in
  x86_64|amd64)
    export DOCKERFILE=Dockerfile
    echo "架构：$ARCH (x86)，使用官方 Playwright 镜像"
    ;;
  aarch64|arm64)
    export DOCKERFILE=Dockerfile.arm64
    echo "架构：$ARCH (ARM)，使用 ARM 兼容镜像（首次构建较慢）"
    ;;
  *)
    echo "警告：未识别架构 $ARCH，默认使用 Dockerfile.arm64"
    export DOCKERFILE=Dockerfile.arm64
    ;;
esac

echo "==> 3/6 生成 .env"
if [ -f .env ]; then
  echo ".env 已存在，跳过生成"
else
  cp .env.example .env
  KEY=""
  if command -v python3 >/dev/null 2>&1; then
    KEY=$(python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())" 2>/dev/null || true)
  fi
  if [ -z "$KEY" ] && command -v openssl >/dev/null 2>&1; then
    # 合法 Fernet key = 32 字节的 urlsafe-base64（44 字符，以 = 结尾）
    KEY=$(openssl rand 32 | base64 | tr '+/' '-_')
  fi
  if [ -z "$KEY" ]; then
    echo "错误：无法生成密钥。请在有 Python 的机器执行："
    echo "  python3 -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
    echo "然后把结果填入 .env 的 VAULT_KEY"
    exit 1
  fi
  SECRET=$(openssl rand -hex 24 2>/dev/null || echo "change-me-$(date +%s)")
  sed -i "s|^VAULT_KEY=.*|VAULT_KEY=$KEY|" .env
  sed -i "s|^FLASK_SECRET=.*|FLASK_SECRET=$SECRET|" .env
  echo "已生成 VAULT_KEY 和 FLASK_SECRET"
  echo "请现在编辑 .env，填入 WECOM_WEBHOOK（企业微信群机器人地址）"
  echo "  文件位置：$(pwd)/.env"
  echo "填好后重新执行：sh deploy.sh"
  exit 0
fi

if ! grep -q '^VAULT_KEY=.\+' .env; then
  echo "错误：.env 中 VAULT_KEY 为空，请先填写"
  exit 1
fi

echo "==> 4/6 检查端口占用"
for PORT in 5000 6080; do
  if command -v ss >/dev/null 2>&1 && ss -ltn 2>/dev/null | grep -q ":$PORT "; then
    echo "警告：端口 $PORT 已被占用，请修改 docker-compose.yml 的 ports 映射"
  fi
done

echo "==> 5/6 构建并启动"
docker compose up -d --build

echo "==> 6/6 完成"
echo "控制台：http://<NAS_IP>:5000/"
echo "noVNC ：http://<NAS_IP>:6080/"
echo "查看日志：docker compose logs -f"
