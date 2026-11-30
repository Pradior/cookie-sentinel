# Cookie Sentinel

多站点 Cookie / UA 采集与定时巡检，跑在 Docker 里。浏览器持久化 profile 放在宿主机，过期后通过企业微信机器人提醒，你在 noVNC 里手动登一次即可刷新。

## 目录

- `config/sites.yaml`：站点清单与登录判定规则
- `config/settings.yaml`：巡检 cron、通知策略、浏览器配置
- `data/vault/`：加密后的 Cookie / UA（已 gitignore）
- `data/profiles/`：各站点独立浏览器 profile
- `data/logs/`：运行日志

## 部署

### 0. 先确认 NAS 架构

官方 Playwright 镜像 `v1.49.1-noble` 只提供 **amd64**（x86_64）。在 NAS 上先执行：

```bash
uname -m
```

- 输出 `x86_64`：直接按下面步骤走。
- 输出 `aarch64` / `armv7l`：把 `Dockerfile` 第一行改为 `FROM python:3.12-slim-bookworm`，并在 pip 安装后加一行 `RUN playwright install chromium --with-deps`，其余不变。ARM 上 Chromium 由 Debian 源提供，首次构建会慢一些。

### 1. 准备密钥

在内网任意有 Python 的机器上执行（NAS 上若没有 Python，可在电脑执行后复制结果）：

```bash
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

把输出填进 `.env` 的 `VAULT_KEY`。同目录下创建 `.env`：

```env
VAULT_KEY=上一步输出的密钥
WECOM_WEBHOOK=https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=你的key
FLASK_SECRET=随便一个长随机字符串
```

### 2. 构建并启动

```bash
docker compose up -d --build
```

### 3. 首次采集每个站点

1. 浏览器打开 `http://<NAS地址>:5000/`
2. 新开标签页打开 `http://<NAS地址>:6080/`，这是 noVNC 桌面，保持打开
3. 在控制台对应站点点「登录刷新」，VNC 里会出现该站点页面
4. 在 VNC 里手动登录（扫码 / 账密 / 二次验证都行）
5. 回到控制台点「保存」，Cookie 和 UA 会加密写入 `data/vault/`
6. 点「放弃」则不保存

以后过期时重复第 3–5 步。

### 4. 巡检

默认每天 09:00 自动巡检一次，结果写进 `data/status.json`；有新过期站点时推送企业微信。也可在控制台点「立即巡检全部」。

手动执行：

```bash
docker compose exec cookie-sentinel python -m src.main check
```

## Facebook / Instagram

国内网络需要在 `config/sites.yaml` 里给对应站点加代理：

```yaml
  - id: facebook
    proxy: http://192.168.1.10:7890
```

代理需从 NAS 可访问。云服务器部署时可留空。

## 安全说明

- Cookie 等同账号密码。加密密钥丢失则无法解密，请备份 `.env`。
- `data/` 和 `.env` 都已 gitignore，不要提交到仓库。
- 控制台的「导出」会下载明文 JSON，只在可信网络使用。
- 只用于你自己的账号；请勿用于绕过他人站点权限。

## 自定义站点

在 `config/sites.yaml` 的 `sites` 下追加一项：

```yaml
  - id: example
    name: 示例站
    home_url: https://example.com
    check_url: https://example.com/settings   # 只有登录态才能打开的页面
    logged_in_selectors:
      - .user-info                            # 登录后才会出现的元素
    logged_in_url_patterns:
      - /settings
```

`check_url` 选一个未登录会跳登录页的地址，判定最准。
