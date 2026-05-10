# Coze Simple Chat

基于 [Coze](https://coze.com) AI 智能体的轻量级网页聊天应用，支持多用户登录，流式输出回复。

## 功能

- 用户名/密码登录
- 与 Coze Bot 实时对话，流式打字机效果
- 多轮对话（自动保存会话 ID）
- 支持多用户，通过环境变量配置

## 本地运行

**1. 安装依赖**

```bash
pip install -r requirements.txt
```

**2. 配置环境变量**

复制 `.env.example` 为 `.env`，填入你的信息：

```bash
cp .env.example .env
```

```
COZE_API_TOKEN=你的 Coze API Token
COZE_BOT_ID=你的 Bot ID
SECRET_KEY=随机字符串（用于 session 加密）
USERS=admin:admin123,user2:pass456
```

- `COZE_API_TOKEN`：在 [coze.com](https://www.coze.com/open/oauth/pats) 生成
- `COZE_BOT_ID`：在 Coze 平台打开 Bot，URL 里的数字 ID
- `USERS`：`用户名:密码` 格式，多个用户用逗号分隔

**3. 启动**

```bash
python app.py
```

访问 `http://localhost:5000`

## 部署到 Railway

1. 将代码推送到 GitHub
2. 在 [Railway](https://railway.app) 新建项目，连接 GitHub 仓库
3. 在 Railway 的 Variables 里添加 `.env` 中的四个变量
4. Railway 会自动用 `Procfile` 启动 gunicorn

## 项目结构

```
├── app.py              # Flask 后端
├── templates/
│   ├── login.html      # 登录页
│   └── chat.html       # 聊天页
├── requirements.txt
├── Procfile            # Railway/Heroku 部署配置
└── .env.example        # 环境变量模板
```
