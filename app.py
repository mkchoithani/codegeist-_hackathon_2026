#!/usr/bin/env python3

import aws_cdk as cdk

from primer_ai_platform.primer_ai_platform_stack import PrimerAiPlatformStack
from primer_ai_platform.modules.ecr_stack_construct import EcrStackConstruct


app = cdk.App()

# ECR Stack - deploy first
ecr_stack = cdk.Stack(app, "PrimerAiEcrStack")
environment = app.node.try_get_context("environment") or "dev"
tags = {
    "Project": "Primer-AI-Platform", 
    "Environment": environment,
    "Stack": "ECR"
}
EcrStackConstruct(ecr_stack, "EcrConstruct", environment=environment, tags=tags)

# Main stack
PrimerAiPlatformStack(app, "PrimerAiPlatformStack")

app.synth()
