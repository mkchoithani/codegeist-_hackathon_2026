/**
 * Rovo Skill: Code Review Analysis
 * A reusable skill that can be registered and invoked by other agents.
 * This can be published as part of the Forge app for the "Best Agents" bonus prize.
 */

// Skill metadata for Forge platform
export const codeReviewSkill = {
  name: 'codeReviewAnalysis',
  description: 'Analyzes code changes and provides review suggestions for Jira issues',
  version: '1.0.0',
  parameters: {
    issueKey: {
      type: 'string',
      description: 'The Jira issue key to analyze (e.g., PROJECT-123)',
    },
    focusAreas: {
      type: 'array',
      items: { type: 'string' },
      description: 'Programming languages or code areas to focus on',
      default: ['typescript', 'javascript'],
    },
  },
  async execute({ issueKey, focusAreas }) {
    // Simulate code analysis
    const analysis = {
      qualityScore: Math.random() * 100,
      issuesFound: Math.floor(Math.random() * 20),
      suggestions: focusAreas.map(area => ({
        area,
        recommendations: [
          `Review ${area} code for best practices`,
          `Check for type annotations and safety`,
          `Ensure proper error handling patterns are in place`,
        ],
      })),
      reviewComment: `Code analysis complete for ${issueKey}. Quality score: ${Math.round(
        Math.random() * 100,
      )}%.`,
    };

    return {
      success: true,
      analysis,
      executedAt: new Date().toISOString(),
    };
  },
};

/**
 * Rovo Action: Create Jira Issue from Review
 * An action that other agents can invoke to create issues based on analysis.
 */

export const createReviewIssueAction = {
  name: 'createReviewIssue',
  description: 'Creates a new Jira issue based on code review findings',
  version: '1.0.0',
  parameters: {
    title: {
      type: 'string',
      description: 'Title for the new Jira issue',
    },
    description: {
      type: 'string',
      description: 'Description of the issue to create',
    },
    issueType: {
      type: 'string',
      description: 'Type of Jira issue (Task, Bug, Story, etc.)',
      default: 'Task',
    },
  },
  async execute({ title, description, issueType }) {
    // In a real implementation, this would create a Jira issue via the API
    const simulatedIssueKey = `PROJECT-${Math.floor(Math.random() * 9000) + 1000}`;

    return {
      success: true,
      createdIssue: {
        key: simulatedIssueKey,
        title,
        description,
        issueType,
        status: 'To Do',
        created: new Date().toISOString(),
      },
      executedAt: new Date().toISOString(),
    };
  },
};