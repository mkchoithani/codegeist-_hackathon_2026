
# AI Document Analysis Platform

A highly configurable, enterprise-grade AI chatbot platform for document analysis and knowledge retrieval. This system can be easily customized for different use cases through simple configuration changes, making it suitable for manufacturing quotes, legal document analysis, medical records processing, financial document review, and more.

## 🚀 Key Features

- **Fully Configurable**: Customize for any domain by updating the `training_materials` folder
- **Semantic Search**: Vector-based document search using AWS Bedrock embeddings
- **Scalable Architecture**: AWS CDK infrastructure with auto-scaling ECS and Lambda
- **Enterprise Ready**: Aurora PostgreSQL with pgvector, CloudFront CDN, and comprehensive security
- **Container-Based**: Dockerized components for consistent deployment across environments

## 🎯 Current Configuration

This instance is currently configured for **manufacturing quote generation and analysis**, but can be easily reconfigured for other document analysis use cases.

## Prerequisites

### AWS Bedrock Foundation Models

Before deploying this system, ensure the following foundation models are enabled in your AWS Bedrock console under "Model access":

#### Required Models (Currently Used):
- **Cohere Embed English** (`cohere.embed-english-v3`) - **Used for text embeddings**
- **Amazon Nova Lite** (`amazon.nova-lite-v1:0`) - **Used for LLM responses**  
- **Claude 3 Haiku** (`anthropic.claude-3-haiku-20240307-v1:0`) - **Used by Bedrock Agent**

#### Optional Models (Referenced in legacy Lambda functions):
- **Amazon Titan Text Embeddings V2** (`amazon.titan-embed-text-v2:0`)
- **Claude 3 Sonnet** (`anthropic.claude-3-sonnet-20240229-v1:0`)

The `cdk.json` file tells the CDK Toolkit how to execute your app.

This project is set up like a standard Python project.  The initialization process also creates
a virtualenv within this project, stored under the .venv directory.  To create the virtualenv
it assumes that there is a `python3` executable in your path with access to the `venv` package.
If for any reason the automatic creation of the virtualenv fails, you can create the virtualenv
manually once the init process completes.

To manually create a virtualenv on MacOS and Linux:

```
$ python3 -m venv .venv
```

After the init process completes and the virtualenv is created, you can use the following
step to activate your virtualenv.

```
$ source .venv/bin/activate
```

If you are a Windows platform, you would activate the virtualenv like this:

```
% .venv\Scripts\activate.bat
```

Once the virtualenv is activated, you can install the required dependencies.

```
$ pip install -r requirements.txt
```

At this point you can now synthesize the CloudFormation template for this code.

```
$ cdk synth
```

You can now begin exploring the source code, contained in the primer_ai_platform directory.
There is also a very trivial test included that can be run like this:

```
$ pytest
```

To add additional dependencies, for example other CDK libraries, just add to
your requirements.txt file and rerun the `pip install -r requirements.txt`
command.

## Useful commands

 * `cdk ls`          list all stacks in the app
 * `cdk synth`       emits the synthesized CloudFormation template
 * `cdk deploy`      deploy this stack to your default AWS account/region
 * `cdk diff`        compare deployed stack with current state
 * `cdk docs`        open CDK documentation

Enjoy!
