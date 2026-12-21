# Forge AI Code Review Assistant

**An Atlassian Forge app that brings AI-powered code review assistance into Jira and Confluence workflows.**

[![DevPost Hackathon 2026](https://img.shields.io/badge/Hackathon-DevPost-important?style=for-the-badge)](https://devpost.com)
[![Forge](https://img.shields.io/badge/Atlassian-Forge-17272B?style=for-the-badge)](https://developer.atlassian.com/forge)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](LICENSE)

---

## 📝 Project Summary

**AI Code Review Assistant** is a Forge-built Atlassian application that transforms how development teams handle code reviews and documentation quality. By integrating directly into Jira issues and Confluence pages, the app provides intelligent code analysis, review suggestions, and documentation insights without leaving the Atlassian ecosystem.

**Built for:** DevPost Hackathon 2026  
**Platform:** Atlassian Forge  
**Languages:** TypeScript, HTML, CSS  
**Founder:** Manish Kumar Chauthani

---

## ✨ Key Features

### Jira Integration
- **Sidebar**: Analyze current Jira issue code changes, provide review suggestions, and track review status
- **Toolbar**: One-click access to code analysis from any Jira issue page
- **Issue linking**: Auto-detect and display current Jira issue key on the sidebar

### Confluence Integration  
- **Sidebar**: Analyze documentation pages, suggest code examples, update API references
- **Toolbar**: Quick analysis of Confluence page content with AI-powered insights
- **Code snippet detection**: Identify and review embedded code within documentation

### Cross-Platform Consistency
- Unified design language across Jira and Confluence
- Consistent UI patterns, typography, and color schemes
- Responsive layouts that work in both product contexts

### AI-Powered Analysis
- Code quality assessments
- Documentation suggestions
- Migration guide recommendations
- Troubleshooting guides
- Test coverage recommendations

---

## 🏗️ Technical Architecture

### Platform
- **Atlassian Forge** - Serverless application platform
- **TypeScript** - Application logic and type safety
- **HTML/CSS/JavaScript** - UI components

### Structure
```
forge-codegeist/
├── manifest.json        # App configuration and permissions
├── atlassian-app.json   # Additional manifest settings
├── atlassian-info.json  # API group definitions
├── src/
│   ├── index.ts         # Main app logic and host detection
│   └── pages/           # HTML UI for each context
│       ├── jira-sidebar.html
│       ├── jira-toolbar.html
│       ├── confluence-sidebar.html
│       └── confluence-toolbar.html
├── images/              # App icons and assets
└── README.md            # Project documentation
```

### Key Technologies
- `@atlassian/forge` - Forge SDK for platform integration
- Forge permissions: `read:jira-issues`, `write:jira-issues`, `read:confluence-content`
- Data expiry: PT24H for cached issue/page data
- REST API calls to Jira and Confluence endpoints

### UI Design
- Atlassian design system compliance
- Consistent component library (buttons, cards, code blocks, status indicators)
- Platform-specific adaptations for Jira vs Confluence contexts

---

## 🚀 Getting Started

### Prerequisites
1. **Atlassian account** with Jira and Confluence access
2. **Forge CLI** installed: `npm install -g @atlassian/cli`
3. **Node.js** 18+ for local development

### Installation
```bash
# Clone the repository
git clone https://github.com/mkchoithani/codegeist-_hackathon_2026.git

# Navigate to the project
cd codegeist-_hackathon_2026/forge-codegeist

# Install dependencies (if any)
npm install

# Start development mode
npx forge tunnel

# Or deploy directly
npx forge deploy
```

### Configuration
1. Create a new Forge app in the Atlassian developer console
2. Configure the manifest with your app ID
3. Set up Jira and Confluence site permissions
4. Enable required API access in your Atlassian site

---

## 📸 Demo Scenario

### Jira Use Case
1. Navigate to any Jira issue with code changes linked
2. Click the **AI Code Review Assistant** sidebar button
3. View automated code analysis including:
   - Code quality score and suggestions
   - Missing JSDoc comments
   - Error handling improvements
   - Test coverage recommendations
4. Click the toolbar button for quick analysis from the issue header

### Confluence Use Case
1. Open a Confluence page with embedded code snippets
2. Click the **AI Code Review Assistant** sidebar button
3. Receive documentation quality insights:
   - Code example relevance assessments
   - API reference update suggestions
   - Migration guide recommendations
   - Troubleshooting guide gaps
4. Use the toolbar button for quick page analysis

---

## 🎯 Hackathon Submissions

This project is submitted to:
- **DevPost Hackathon 2026**
- **Category:** AI & Developer Tools
- **Focus:** Atlassian ecosystem integration

**Live Demo:** [Add your DevPost link here]  
**GitHub:** [https://github.com/mkchoithani/codegeist-_hackathon_2026](https://github.com/mkchoithani/codegeist-_hackathon_2026)

---

## 📜 License

This project is licensed under the **MIT License** - see the [LICENSE](LICENSE) file for details.

---

## 🙏 Acknowledgments

- Built with ❤️ using [Atlassian Forge](https://developer.atlassian.com/forge)
- Inspired by the need to reduce context switching in developer workflows
- Thanks to the Atlassian developer community for excellent documentation