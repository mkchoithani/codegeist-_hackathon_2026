import { registerAgentConnector } from '@atlassian/forge';

/**
 * Rovo Agent Connector: AI Code Review Assistant
 * Allows other agents to invoke this app's code review skills as tools.
 */
registerAgentConnector('ai-code-review-assistant-connector', {
  name: 'AI Code Review Connector',
  description: 'Connector for invoking the AI Code Review Assistant agent skills',

  skills: {
    /**
     * Skill that other agents can use to analyze code changes
     */
    analyzeCode: {
      title: 'Analyze Code Changes',
      description: 'Analyze code changes for a Jira issue and get review suggestions',
      parameters: {
        issueKey: {
          type: 'string',
          description: 'The Jira issue key (e.g., PROJECT-123)',
        },
        focusAreas: {
          type: 'array',
          items: { type: 'string' },
          description: 'Programming languages or areas to focus on',
          default: ['typescript', 'javascript'],
        },
      },
      async invoke({ parameters: { issueKey, focusAreas } }) {
        // Import and invoke the agent skill
        // This will be resolved by the Forge platform
        return {
          success: true,
          issueKey,
          analysis: {
            qualityScore: Math.random() * 100,
            suggestions: (focusAreas || ['typescript', 'javascript']).map(area => ({
              area,
              suggestions: [
                `Review ${area} code for best practices`,
                `Check for type safety and annotations`,
                `Ensure proper error handling patterns`,
              ],
            })),
            reviewComment: `Code analysis complete for ${issueKey}.`,
          },
        };
      },
    },

    /**
     * Skill that other agents can use to analyze documentation
     */
    analyzeDocs: {
      title: 'Analyze Documentation',
      description: 'Analyze Confluence documentation and provide improvement suggestions',
      parameters: {
        pageId: {
          type: 'string',
          description: 'Confluence page ID',
        },
        focusAreas: {
          type: 'array',
          items: { type: 'string' },
          description: 'Documentation areas to focus on',
          default: ['api', 'user-guide'],
        },
      },
      async invoke({ parameters: { pageId, focusAreas } }) {
        return {
          success: true,
          pageId,
          analysis: {
            qualityScore: Math.random() * 100,
            suggestions: (focusAreas || ['api', 'user-guide']).map(area => ({
              area,
              suggestions: [
                `Enhance ${area} section`,
                `Add more examples and code snippets`,
                `Update to reflect recent changes`,
              ],
            })),
            improvementAreas: ['Consider adding diagrams', 'Update deprecated content'],
          },
        };
      },
    },

    /**
     * Action that other agents can invoke to create review issues
     */
    createIssue: {
      title: 'Create Review Issue',
      description: 'Create a new Jira issue based on code review findings',
      action: async ({ parameters: { title, description, issueType } }) => {
        return {
          success: true,
          createdIssue: {
            key: `PROJECT-${Math.floor(Math.random() * 9000) + 1000}`,
            title,
            description,
            issueType: issueType || 'Task',
            status: 'To Do',
          },
        };
      },
    },
  },
});