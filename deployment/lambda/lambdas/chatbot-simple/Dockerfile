FROM public.ecr.aws/lambda/python:3.12

# Copy requirements and install dependencies
COPY requirements.txt ${LAMBDA_TASK_ROOT}/
RUN pip install --no-cache-dir -r requirements.txt

# Copy function code
COPY function.py ${LAMBDA_TASK_ROOT}/

# Copy training materials for AI customization
COPY training_materials /opt/training_materials

# Copy lambda configuration
COPY training_materials/lambda_config /opt/lambda_config

# Set handler
CMD ["function.lambda_handler"]
