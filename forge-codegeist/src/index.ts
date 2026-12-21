import { register } from '@atlassian/forge';

// Initialize the app
register(({ host }, { logger }) => {
  logger.info('AI Code Review Assistant is running!');

  // Handle different host platforms
  if (host === 'jira') {
    return getJiraIntegration();
  } else if (host === 'confluence') {
    return getConfluenceIntegration();
  }

  return {
    type: 'default',
    title: 'AI Code Review Assistant',
    body: {
      type: 'html',
      content: `<div style="padding: 20px; font-family: Arial, sans-serif;">
        <h2>AI Code Review Assistant</h2>
        <p>This app works within Jira and Confluence products.</p>
        <ul>
          <li>🔍 Smart code review analysis</li>
          <li>📊 Jira issue integration</li>
          <li>📄 Confluence content insights</li>
          <li>🤖 AI-powered suggestions</li>
        </ul>
      </div>`,
    },
  };
});

/**
 * Jira Integration Module
 */
function getJiraIntegration() {
  return {
    type: 'default',
    title: 'Code Review Assistant',
    body: {
      type: 'html',
      content: `<div style="padding: 20px; font-family: Arial, sans-serif;">
        <h2>🔍 AI Code Review Assistant</h2>
        <p>Integrated with Jira Software.</p>

        <div style="margin: 20px 0;">
          <h3>Features:</h3>
          <ul>
            <li>Analyze code changes from Jira issues</li>
            <li>Provide review comments and suggestions</li>
            <li>Track review status with Jira workflow</li>
            <li>Link reviews to Jira tickets</li>
          </ul>
        </div>

        <div style="background: #f0f8ff; padding: 15px; border-radius: 8px; margin: 20px 0;">
          <h4>Current Jira Issue: <span id="jira-issue-key">Loading...</span></h4>
          <p>Connecting to Jira to fetch current issue context...</p>
        </div>

        <button id="analyze-code" style="padding: 10px 20px; background: #1a73e8; color: white; border: none; border-radius: 4px; cursor: pointer;">
          Analyze Code
        </button>

        <div id="review-results" style="margin-top: 20px; display: none; max-height: 400px; overflow-y: auto;"></div>
      </div>`,
    },
  };
}

/**
 * Confluence Integration Module
 */
function getConfluenceIntegration() {
  return {
    type: 'default',
    title: 'Code Review Assistant',
    body: {
      type: 'html',
      content: `<div style="padding: 20px; font-family: Arial, sans-serif;">
        <h2>📄 Code Review Assistant for Confluence</h2>
        <p>Integrated with Confluence documentation.</p>

        <div style="margin: 20px 0;">
          <h3>Features:</h3>
          <ul>
            <li>Analyze code snippets in Confluence pages</li>
            <li>Provide documentation quality suggestions</li>
            <li>Link code reviews to Confluence content</li>
            <li>Track documentation improvements</li>
          </ul>
        </div>

        <div style="background: #f0f8ff; padding: 15px; border-radius: 8px; margin: 20px 0;">
          <h4>Current Confluence Page: <span id="confluence-page-title">Loading...</span></h4>
          <p>Connecting to Confluence to fetch page context...</p>
        </div>

        <button id="analyze-docs" style="padding: 10px 20px; background: #1a73e8; color: white; border: none; border-radius: 4px; cursor: pointer;">
          Analyze Documentation
        </button>

        <div id="doc-results" style="margin-top: 20px; display: none; max-height: 400px; overflow-y: auto;"></div>
      </div>`,
    },
  };
}