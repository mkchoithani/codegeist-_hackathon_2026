# ✈️ Aviation AI Chatbot

An enterprise-ready, AWS-native AI chatbot built for parts manufacturing documentation support. This React + Lambda application connects to Amazon Bedrock for knowledge-based retrieval and presents a sleek, professional interface tailored for technical operators and production systems engineers.

---

## 🧩 Features

- **Modern UI** with professional styling and responsive layout
- **Lambda + Bedrock** integration via knowledge base agent
- **Text, image, and document link rendering**
- **Signed PDF URLs** deep-link directly to the correct page
- **Modular React components** with maintainable layout and design
- **Status bar + version info** in fixed header
- **Presigned S3 proxy** with secure document access via API Gateway

---

## 🖥️ Tech Stack

| Layer         | Tech                                 |
|---------------|--------------------------------------|
| Frontend      | React, React Router, react-chat-elements |
| Backend       | AWS Lambda (Python), Amazon Bedrock, S3 |
| Styling       | Inline styles (clean, minimal, scalable) |
| Infra         | API Gateway, S3 signed URLs, CDK (optional) |

---

## 📁 Key Folder Structure

```
lib/chat-ui-react/
├── src/
│   ├── components/
│   │   ├── chat/
│   │   │   ├── MessageListView.jsx
│   │   │   ├── CustomSignedUrlMessage.jsx
│   │   │   ├── CustomImageMessage.jsx
│   │   │   ├── CustomFileMessage.jsx
│   │   └── layout/
│   │       └── ChatLayoutWrapper.jsx
│   ├── context/
│   │   └── ChatProvider.jsx
│   ├── pages/
│   │   └── Chat/ChatPage.jsx
│   └── App.jsx
```

---

## 🚀 Deployment Notes

### Lambda Setup

- Uses `function.py` to:
  - Query Bedrock with prompt
  - Parse `citations[]` from Bedrock
  - Return structured `text`, `images[]`, `links[]`
  - Deep-link to PDF pages via `#page=...` in presigned S3 URLs

### Environment Variables Required

| Variable | Description |
|----------|-------------|
| `BUCKET_NAME` | Your S3 source bucket |
| `MODEL_ID` | Bedrock model (e.g. `anthropic.claude-3-sonnet-20240229-v1:0`) |
| `KNOWLEDGE_BASE_ID` | ID of Bedrock knowledge base |
| `AWS_REGION` | Region (e.g. `us-east-1`) |

---

## 🧪 Local Development

```bash
cd lib/chat-ui-react
npm install
npm run dev
```

Ensure `REACT_APP_API_URL` is set via a script tag or injected config (e.g., CloudFront + index.html).

---

## ✅ Status Display

- **Header**: "Aviation Chatbot" + version (v1.0.0)
- **Footer**: Year + organization branding
- Easy to toggle online/offline or multi-environment status

---

## 📌 To-Do / Optional Enhancements

- [ ] PDF thumbnails for links
- [ ] Chat streaming support
- [ ] Role-based SSO integration
- [ ] Tenant-aware theming
- [ ] Upload UI for user-submitted PDFs

---

## 📄 License

© 2025 Flight Systems AI. All Rights Reserved.