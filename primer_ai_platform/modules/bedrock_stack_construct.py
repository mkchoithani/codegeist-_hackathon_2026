from aws_cdk import (
    Stack,
    aws_bedrock as bedrock,
    aws_iam as iam,
    aws_ssm as ssm,
    CfnOutput,
)
from constructs import Construct
from typing import Dict, Any
import os
import yaml
import json

class BedrockStackConstruct(Construct):
    """
    CDK Construct for Three-Agent Bedrock System
    
    This construct creates:
    - Document Analysis Agent (for information retrieval)
    - Quote Generation Agent (for manufacturing quotes)
    - Request Router Agent (for routing requests)
    - Agent aliases for each
    - IAM roles for all agents
    - SSM parameters for agent IDs
    """
    
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        chatbot_lambda_arn: str,
        environment: str,
        tags: Dict[str, str],
        **kwargs
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)
        
        # Create shared IAM Role for all Bedrock Agents
        self.agent_role = iam.Role(
            self, "AgentRole",
            assumed_by=iam.ServicePrincipal("bedrock.amazonaws.com"),
            description="Role for all Bedrock Agents to invoke Lambda functions"
        )
        
        # Add policies to the agent role
        self.agent_role.add_to_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=[
                    "bedrock:InvokeModel",
                    "bedrock:InvokeModelWithResponseStream"
                ],
                resources=["*"]
            )
        )
        
        self.agent_role.add_to_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=["lambda:InvokeFunction"],
                resources=[
                    chatbot_lambda_arn,
                    f"{chatbot_lambda_arn}:*"
                ]
            )
        )
        
        # Get training materials path
        training_materials_path = os.path.join(os.path.dirname(__file__), "..", "..", "deployment", "lambda", "lambdas", "chatbot-simple", "training_materials", "agent_instructions")
        
        # Agent configurations
        agent_configs = [
            {
                'config_file': 'bedrock_agent_config.yaml',
                'instructions_file': 'bedrock_agent_instructions.md',
                'construct_suffix': 'DocumentAnalysis',
                'ssm_suffix': 'document_analysis'
            },
            {
                'config_file': 'quote_generation_agent_config.yaml', 
                'instructions_file': 'quote_generation_agent_instructions.md',
                'construct_suffix': 'QuoteGeneration',
                'ssm_suffix': 'quote_generation'
            },
            {
                'config_file': 'router_agent_config.yaml',
                'instructions_file': 'router_agent_instructions.md',
                'construct_suffix': 'Router',
                'ssm_suffix': 'router'
            }
        ]
        
        # Store agents and aliases for reference
        self.agents = {}
        self.agent_aliases = {}
        
        # Create each agent
        for i, agent_config in enumerate(agent_configs):
            # Load configuration
            config_path = os.path.join(training_materials_path, agent_config['config_file'])
            with open(config_path, 'r') as f:
                config = yaml.safe_load(f)
            
            # Load instructions  
            instructions_path = os.path.join(training_materials_path, agent_config['instructions_file'])
            with open(instructions_path, 'r') as f:
                agent_instructions = f.read()
            
            # Convert API schema from YAML to JSON string
            api_schema = json.dumps(config['api_schema']) if 'api_schema' in config else None
            
            # Create agent action groups
            action_groups = []
            if api_schema and 'action_groups' in config:
                for action_group in config['action_groups']:
                    action_groups.append(
                        bedrock.CfnAgent.AgentActionGroupProperty(
                            action_group_name=action_group['name'],
                            description=action_group['description'],
                            action_group_executor=bedrock.CfnAgent.ActionGroupExecutorProperty(
                                lambda_=chatbot_lambda_arn
                            ),
                            api_schema=bedrock.CfnAgent.APISchemaProperty(
                                payload=api_schema
                            )
                        )
                    )
            
            # Create Bedrock Agent with version-based resource ID to force replacement on updates
            agent_version = config['agent']['name'].split('-v')[-1] if '-v' in config['agent']['name'] else '1'
            agent_resource_id = f"Agent{agent_config['construct_suffix']}V{agent_version}"
            
            agent = bedrock.CfnAgent(
                self, agent_resource_id,
                agent_name=f"{config['agent']['name']}-{environment}",
                agent_resource_role_arn=self.agent_role.role_arn,
                description=config['agent']['description'],
                foundation_model=config['agent']['foundation_model'],
                idle_session_ttl_in_seconds=config['agent']['idle_session_ttl_seconds'],
                instruction=agent_instructions,
                action_groups=action_groups if action_groups else None
            )
            
            # Create Agent Alias with version-based resource ID
            alias_resource_id = f"AgentAlias{agent_config['construct_suffix']}V{agent_version}"
            
            agent_alias = bedrock.CfnAgentAlias(
                self, alias_resource_id,
                agent_alias_name="production",
                agent_id=agent.attr_agent_id,
                description=f"Production alias for {config['agent']['name']}"
            )
            
            # Add dependency
            agent_alias.add_dependency(agent)
            
            # Store references
            self.agents[agent_config['ssm_suffix']] = agent
            self.agent_aliases[agent_config['ssm_suffix']] = agent_alias
            
            # Create SSM Parameters for each agent
            ssm.StringParameter(
                self, f"AgentIdParameter{agent_config['construct_suffix']}",
                parameter_name=f"/primer/{environment}/bedrock_agent_id_{agent_config['ssm_suffix']}",
                string_value=agent.attr_agent_id,
                description=f"Bedrock {agent_config['construct_suffix']} Agent ID"
            )
            
            ssm.StringParameter(
                self, f"AgentAliasIdParameter{agent_config['construct_suffix']}", 
                parameter_name=f"/primer/{environment}/bedrock_agent_alias_id_{agent_config['ssm_suffix']}",
                string_value=agent_alias.attr_agent_alias_id,
                description=f"Bedrock {agent_config['construct_suffix']} Agent Alias ID"
            )
            
            # Apply tags to agent resources
            if hasattr(agent, 'tags') and agent.tags is not None:
                agent.tags.update(tags)
            else:
                agent.tags = tags
                
            if hasattr(agent_alias, 'tags') and agent_alias.tags is not None:
                agent_alias.tags.update(tags)
            else:
                agent_alias.tags = tags
            
            # Create outputs for each agent
            CfnOutput(
                self, f"AgentId{agent_config['construct_suffix']}",
                description=f"Bedrock {agent_config['construct_suffix']} Agent ID",
                value=agent.attr_agent_id,
                export_name=f"{environment}:{agent_config['construct_suffix']}AgentId"
            )
            
            CfnOutput(
                self, f"AgentAliasId{agent_config['construct_suffix']}",
                description=f"Bedrock {agent_config['construct_suffix']} Agent Alias ID", 
                value=agent_alias.attr_agent_alias_id,
                export_name=f"{environment}:{agent_config['construct_suffix']}AgentAliasId"
            )
        
        # Expose the document analysis agent as the main agent
        self.agent = self.agents['document_analysis']
        self.agent_alias = self.agent_aliases['document_analysis']
        
        # Main SSM parameters
        self.agent_id_param = ssm.StringParameter(
            self, "AgentIdParameter",
            parameter_name=f"/primer/{environment}/bedrock_agent_id",
            string_value=self.agent.attr_agent_id,
            description="Bedrock Agent ID (Document Analysis)"
        )
        
        self.agent_alias_id_param = ssm.StringParameter(
            self, "AgentAliasIdParameter", 
            parameter_name=f"/primer/{environment}/bedrock_agent_alias_id",
            string_value=self.agent_alias.attr_agent_alias_id,
            description="Bedrock Agent Alias ID (Document Analysis)"
        )
        
        # Apply tags to the shared role
        for key, value in tags.items():
            self.agent_role.node.add_metadata(key, value)
        
        # Main outputs
        self.agent_id_output = CfnOutput(
            self, "AgentId",
            description="Bedrock Agent ID (Document Analysis)",
            value=self.agent.attr_agent_id,
            export_name=f"{environment}:AgentId"
        )
        
        self.agent_alias_id_output = CfnOutput(
            self, "AgentAliasId",
            description="Bedrock Agent Alias ID (Document Analysis)", 
            value=self.agent_alias.attr_agent_alias_id,
            export_name=f"{environment}:AgentAliasId"
        )