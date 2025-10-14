# Multi-stage Dockerfile for NASG AI Lambda Functions
# Build chatbot-simple and rag-chatbot lambda functions

# Base stage with common dependencies
FROM public.ecr.aws/lambda/python:3.12 AS base

# Install system dependencies
RUN microdnf update -y && \
    microdnf install -y gcc postgresql-devel && \
    microdnf clean all

# Copy requirements and install common dependencies
COPY requirements.txt /tmp/
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# Create base working directory
WORKDIR ${LAMBDA_TASK_ROOT}

# Chatbot Simple Lambda
FROM base AS chatbot-simple
COPY lambdas/chatbot-simple/requirements.txt /tmp/lambda-requirements.txt
RUN pip install --no-cache-dir -r /tmp/lambda-requirements.txt
COPY lambdas/chatbot-simple/function.py ${LAMBDA_TASK_ROOT}/function.py
COPY lambdas/chatbot-simple/training_materials ${LAMBDA_TASK_ROOT}/training_materials
CMD ["function.lambda_handler"]

# RAG Chatbot Lambda
FROM base AS rag-chatbot
COPY lambdas/rag-chatbot/requirements.txt /tmp/lambda-requirements.txt
RUN pip install --no-cache-dir -r /tmp/lambda-requirements.txt
COPY lambdas/rag-chatbot/function.py ${LAMBDA_TASK_ROOT}/function.py
CMD ["function.lambda_handler"]

# Data Loader Lambda
FROM base AS data-loader
COPY lambdas/data-loader/requirements.txt /tmp/lambda-requirements.txt
RUN pip install --no-cache-dir -r /tmp/lambda-requirements.txt
COPY lambdas/data-loader/function.py ${LAMBDA_TASK_ROOT}/function.py
CMD ["function.lambda_handler"]

# Auth Lambda Authorizer
FROM base AS auth-lambda-authorizer
COPY lambdas/auth-lambda-authorizer/requirements.txt /tmp/lambda-requirements.txt
RUN pip install --no-cache-dir -r /tmp/lambda-requirements.txt
COPY lambdas/auth-lambda-authorizer/function.py ${LAMBDA_TASK_ROOT}/function.py
CMD ["function.lambda_handler"]

# Auth Endpoints Lambda
FROM base AS auth-endpoints
COPY lambdas/auth-endpoints/requirements.txt /tmp/lambda-requirements.txt
RUN pip install --no-cache-dir -r /tmp/lambda-requirements.txt
COPY lambdas/auth-endpoints/function.py ${LAMBDA_TASK_ROOT}/function.py
CMD ["function.lambda_handler"]

# Seed Users Lambda
FROM base AS seed-users
COPY lambdas/seed-users/requirements.txt /tmp/lambda-requirements.txt
RUN pip install --no-cache-dir -r /tmp/lambda-requirements.txt
COPY lambdas/seed-users/function.py ${LAMBDA_TASK_ROOT}/function.py
CMD ["function.lambda_handler"]