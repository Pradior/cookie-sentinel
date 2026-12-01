# Cookie Sentinel

多站点 Cookie / UA 采集与定时巡检，跑在 Docker 里。浏览器持久化 profile 放在宿主机，过期后通过企业微信机器人提醒，你在 noVNC 里手动登一次即可刷新。

## 目录

- `config/sites.yaml`：站点清单与登录判定规则
- `config/settings.yaml`：巡检 cron、通知策略、浏览器配置
- `data/vault/`：加密后的 Cookie / UA（已 gitignore）
- `data/profiles/`：各站点独立浏览器 profile
- `data/logs/`：运行日志

## 绿联 NAS（UGOS）部署

### 方式一：图形界面直接部署（推荐，无需 SSH）

镜像已构建好发布在 `ghcr.io/pradior/cookie-sentinel:latest`，同时支持 x86 和 ARM，**不需要本地源码构建**。

1. **准备环境变量文件**：在电脑上新建文本文件，填入以下内容，把密钥和 webhook 换成你自己的：
   ```env
   VAULT_KEY=你的Fernet密钥
   WECOM_WEBHOOK=https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=你的key
   FLASK_SECRET=随便一个长随机字符串
   ```
   密钥生成命令：`python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`

2. **在绿联文件管理建目录**：共享文件夹 → `docker` → 新建文件夹 `cookie-sentinel`，进去后再建 `config` 和 `data` 两个子文件夹。把上一步的文件命名为 `.env` 上传进去。

3. **上传配置文件**：把仓库里的 `config/sites.yaml` 和 `config/settings.yaml` 上传到刚才建的 `config` 文件夹。

4. **创建项目**：打开 Docker 应用 → **项目** → **创建** → 项目名填 `cookie-sentinel`，存储路径选刚建的 `cookie-sentinel` 文件夹。

5. **粘贴 Compose**：把 `docker-compose.gui.yml` 的内容粘贴进 Compose 编辑器，点部署。

6. **访问**：`http://NAS的IP:5000/` 控制台，`http://NAS的IP:6080/vnc.html` noVNC，之后按「首次采集每个站点」操作。

> 如果 GHCR 拉取超时：绿联 Docker 的镜像加速器对 ghcr.io 不一定生效。可改用下方「方式二」SSH 本地构建，或给 NAS 配置代理。

### 方式二：SSH 本地构建

> 适合拉不到 GHCR 镜像、或想改代码后自己构建的场景。

前置：桌面进入 **应用中心 → Docker → 安装**，选一个空间安装。安装后「文件管理 → 共享文件夹」会自动出现 `docker` 目录。方式二还需进入 **控制面板 → 系统设置 → 开发者模式** 开启 **SSH**，并建议配置镜像加速器。

方式一的 Compose 内容（`docker-compose.gui.yml`）：

```yaml
services:
  cookie-sentinel:
    image: ghcr.io/pradior/cookie-sentinel:latest
    container_name: cookie-sentinel
    restart: unless-stopped
    ports:
      - "5000:5000"
      - "6080:6080"
    volumes:
      - ./config:/app/config:ro
      - ./data:/app/data
    environment:
      TZ: Asia/Shanghai
      VAULT_KEY: ${VAULT_KEY}
      WECOM_WEBHOOK: ${WECOM_WEBHOOK}
      FLASK_SECRET: ${FLASK_SECRET}
    shm_size: "1gb"
```

### 一键部署

用终端 SSH 连接 NAS（Windows 可用 PowerShell 或 Tabby）：

```bash
ssh 管理员账号@NAS的IP
sudo -i
cd /volume1/docker          # 若存储空间不是 1，改成实际卷号
git clone https://github.com/Pradior/cookie-sentinel.git
cd cookie-sentinel
sh deploy.sh
```

脚本会自动：检测架构选择对应 Dockerfile（`x86_64` 用官方镜像，`aarch64` 用 ARM 兼容镜像）、生成 `.env` 和密钥、检查端口、构建启动。

**第一次运行会在生成 `.env` 后停下**，提示你去填企业微信群机器人地址：

```bash
vi .env        # 把 WECOM_WEBHOOK= 后面填上完整 webhook 地址
sh deploy.sh   # 再跑一次完成构建
```

不会用 `vi` 的话，也可以在绿联「文件管理」里找到 `docker/cookie-sentinel/.env`，用文本编辑器打开填写。

### 访问

- 控制台：`http://NAS的IP:5000/`
- noVNC：`http://NAS的IP:6080/vnc.html`

之后按下面「首次采集每个站点」操作即可。

### 绿联常见问题

- **构建时拉不到镜像**：确认已配置镜像加速器；ARM 机型用 `Dockerfile.arm64` 时还需要能访问 `playwright.azureedge.net` 下载 Chromium，网络不通的话可在电脑上构建好镜像再 `docker save` 传到 NAS `docker load`。
- **端口冲突**：5000/6080 被占用时，改 `docker-compose.yml` 里 `ports` 的左侧端口（如 `"5001:5000"`），浏览器访问改用新端口，右侧不要动。
- **容器反复重启**：`docker compose logs -f` 看日志，最常见是 `.env` 里 webhook 为空或密钥格式错误。
- **数据持久化**：Cookie、profile、日志都在项目的 `data/` 目录（已挂载到容器），只要不删这个目录，重建容器不会丢。

## 通用部署

### 1. 准备密钥

```bash
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

把输出填进 `.env` 的 `VAULT_KEY`。同目录下创建 `.env`：

```env
VAULT_KEY=上一步输出的密钥
WECOM_WEBHOOK=https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=你的key
FLASK_SECRET=随便一个长随机字符串
```

ARM 设备（如 DH4300 Plus）构建时执行：

```bash
DOCKERFILE=Dockerfile.arm64 docker compose up -d --build
```

x86 设备直接：

```bash
docker compose up -d --build
```

### 2. 首次采集每个站点

1. 浏览器打开控制台 `http://<NAS地址>:5000/`
2. 在对应站点点「登录刷新」——页面会弹出一个窗口，里面是 noVNC 远程桌面，站点页面会自动打开
3. 在弹窗里手动登录（扫码 / 账密 / 二次验证都行）
4. 登录完成后点弹窗底部的「保存并关闭」，Cookie 和 UA 会加密写入 `data/vault/`
5. 登录失败就点「放弃」（或按 Esc、点弹窗外的遮罩）

全程在一个页面完成，不用再手动切换标签页。以后过期时重复第 2–4 步。

> noVNC 弹窗地址默认按「访问控制台的主机名 + 6080 端口」自动拼接。如果你把 noVNC 映射到了别的外部端口（例如 16080），在 `.env` 里设置 `NOVNC_PUBLIC_URL=http://NAS地址:16080/vnc.html`，然后重启容器。

### 3. 巡检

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
