import { registerAgent } from '@atlassian/forge';

/**
 * Rovo Agent: Code Review Assistant
 * An agent that can be invoked by other agents to provide code review analysis
 * within Jira and Confluence contexts.
 */
registerAgent('ai-code-review-assistant', {
  name: 'AI Code Review Assistant',
  description: 'Provides intelligent code review analysis and suggestions for Jira issues and Confluence pages',
  modules: {
    /**
     * Skill: Analyze code changes linked to a Jira issue
     */
    analyzeCodeChanges: {
      title: 'Analyze Code Changes',
      description: 'Analyzes code changes associated with a Jira issue and provides review suggestions',
      parameters: {
        issueKey: {
          type: 'string',
          description: 'The Jira issue key (e.g., PROJECT-123)',
        },
        focusAreas: {
          type: 'array',
          items: { type: 'string' },
          description: 'Areas to focus on (e.g., ["typescript", "javascript", "python"])',
          default: ['typescript', 'javascript'],
        },
      },
      async invoke({ parameters: { issueKey, focusAreas } }) {
        // In a real implementation, this would call the Forge LLM API or
        // integrate with actual code analysis tools
        return {
          success: true,
          issueKey,
          analysis: {
            qualityScore: Math.random() * 100,
            suggestions: focusAreas.map(area => ({
              area,
              suggestions: [
                `Consider best practices for ${area}`,
                `Add type annotations where missing`,
                `Ensure proper error handling`,
              ],
            })),
            reviewComment: `Code review for ${issueKey}: Overall good quality with room for improvement in testing and documentation.`,
            linkedIssues: [],
          },
          executionTime: new Date().toISOString(),
        };
      },
    },

    /**
     * Skill: Provide Confluence documentation insights
     */
    analyzeDocumentation: {
      title: 'Analyze Documentation',
      description: 'Provides insights and suggestions for Confluence documentation',
      parameters: {
        pageId: {
          type: 'string',
          description: 'The Confluence page ID',
        },
        focusAreas: {
          type: 'array',
          items: { type: 'string' },
          description: 'Areas to focus on (e.g., ["api", "ui", "documentation"])',
          default: ['api', 'documentation'],
        },
      },
      async invoke({ parameters: { pageId, focusAreas } }) {
        return {
          success: true,
          pageId,
          analysis: {
            qualityScore: Math.random() * 100,
            suggestions: focusAreas.map(area => ({
              area,
              suggestions: [
                `Enhance ${area} section with more examples`,
                `Add code snippets for clarity`,
                `Update links to recent resources`,
              ],
            })),
            improvementAreas: [
              'Consider adding more visual diagrams',
              'Update deprecated information',
              'Add contributor guide',
            ],
          },
          executionTime: new Date().toISOString(),
        };
      },
    },

    /**
     * Action: Create Jira issue from agent recommendation
     */
    createReviewIssue: {
      title: 'Create Review Issue',
      description: 'Creates a new Jira issue based on agent findings',
      action: async ({ parameters: { title, description, issueType = 'Task' } }) => {
        // This would use Forge's issue creation API
        return {
          success: true,
          createdIssue: {
            key: `PROJECT-${Math.floor(Math.random() * 9000) + 1000}`,
            title,
            description,
            issueType,
            status: 'To Do',
          },
          executionTime: new Date().toISOString(),
        };
      },
    },
  },
});