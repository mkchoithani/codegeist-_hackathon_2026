from aws_cdk import (
    Stack,
    aws_apigateway as apigateway,
    aws_cloudfront as cloudfront,
    aws_iam as iam,
    aws_lambda as _lambda,
    RemovalPolicy,
    Duration,
    CfnOutput,
)
from constructs import Construct
from typing import Dict, Any

class ApiStackConstruct(Construct):
    """
    CDK Construct for API Gateway and CloudFront Distribution
    
    This construct creates:
    - REST API Gateway with CORS support and Lambda integration
    - CloudFront distribution for frontend S3 bucket
    """
    
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        frontend_bucket,
        chatbot_lambda_arn: str,
        auth_lambda_arn: str,
        auth_authorizer_lambda_arn: str,
        origin_access_identity,
        tags: Dict[str, str],
        **kwargs
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)
        
        # Create REST API Gateway
        self.api = apigateway.RestApi(
            self, "primer_ai_platform_api",
            description="API Gateway for Primer AI Platform",
            rest_api_name="primer-ai-platform-api",
            deploy_options=apigateway.StageOptions(
                stage_name="prod",
                description="Production stage for Primer AI Platform API"
            )
        )
        
        # Add CORS preflight for root
        self.api.root.add_method(
            "OPTIONS",
            apigateway.MockIntegration(
                integration_responses=[
                    apigateway.IntegrationResponse(
                        status_code="204",
                        response_parameters={
                            "method.response.header.Access-Control-Allow-Headers": "'Content-Type,Authorization'",
                            "method.response.header.Access-Control-Allow-Origin": "'*'",
                            "method.response.header.Access-Control-Allow-Methods": "'POST,GET,OPTIONS'",
                            "method.response.header.Access-Control-Max-Age": "'300'"
                        }
                    )
                ],
                request_templates={
                    "application/json": "{ statusCode: 200 }"
                }
            ),
            method_responses=[
                apigateway.MethodResponse(
                    status_code="204",
                    response_parameters={
                        "method.response.header.Access-Control-Allow-Headers": True,
                        "method.response.header.Access-Control-Allow-Origin": True,
                        "method.response.header.Access-Control-Allow-Methods": True,
                        "method.response.header.Access-Control-Max-Age": True
                    }
                )
            ]
        )
        
        # Create Lambda authorizer
        lambda_authorizer = apigateway.TokenAuthorizer(
            self, "PrimerLambdaAuthorizer",
            handler=_lambda.Function.from_function_arn(self, "AuthLambdaAuthorizer", auth_authorizer_lambda_arn),
            identity_source="method.request.header.Authorization",
            validation_regex="Bearer.*"
        )
        
        # Create /api resource and subresources
        api_resource = self.api.root.add_resource("api")
        
        # Create /api/auth resource for authentication endpoints (no authorization required)
        auth_resource = api_resource.add_resource("auth")
        login_resource = auth_resource.add_resource("login")
        register_resource = auth_resource.add_resource("register")
        verify_resource = auth_resource.add_resource("verify")
        logout_resource = auth_resource.add_resource("logout")
        
        # Create /api/chat resource (protected with authorization)
        chat_resource = api_resource.add_resource("chat")
        
        # Create session management endpoints under /api/chat/sessions
        sessions_resource = chat_resource.add_resource("sessions")
        session_messages_resource = sessions_resource.add_resource("{sessionId}").add_resource("messages")
        
        # Add CORS preflight for /chat
        chat_resource.add_method(
            "OPTIONS",
            apigateway.MockIntegration(
                integration_responses=[
                    apigateway.IntegrationResponse(
                        status_code="204",
                        response_parameters={
                            "method.response.header.Access-Control-Allow-Headers": "'Content-Type,Authorization'",
                            "method.response.header.Access-Control-Allow-Origin": "'*'",
                            "method.response.header.Access-Control-Allow-Methods": "'POST,GET,OPTIONS'",
                            "method.response.header.Access-Control-Max-Age": "'300'"
                        }
                    )
                ],
                request_templates={
                    "application/json": "{ statusCode: 200 }"
                }
            ),
            method_responses=[
                apigateway.MethodResponse(
                    status_code="204",
                    response_parameters={
                        "method.response.header.Access-Control-Allow-Headers": True,
                        "method.response.header.Access-Control-Allow-Origin": True,
                        "method.response.header.Access-Control-Allow-Methods": True,
                        "method.response.header.Access-Control-Max-Age": True
                    }
                )
            ]
        )
        
        # Create Lambda integrations
        chatbot_lambda_integration = apigateway.LambdaIntegration(
            handler=_lambda.Function.from_function_arn(self, "ChatbotLambda", chatbot_lambda_arn),
            integration_responses=[
                apigateway.IntegrationResponse(
                    status_code="200",
                    response_parameters={
                        "method.response.header.Access-Control-Allow-Origin": "'*'"
                    }
                )
            ]
        )
        
        auth_lambda_integration = apigateway.LambdaIntegration(
            handler=_lambda.Function.from_function_arn(self, "AuthLambda", auth_lambda_arn),
            integration_responses=[
                apigateway.IntegrationResponse(
                    status_code="200",
                    response_parameters={
                        "method.response.header.Access-Control-Allow-Origin": "'*'"
                    }
                )
            ]
        )
        
        # Add authentication endpoints (no authorization required)
        for resource in [login_resource, register_resource, verify_resource, logout_resource]:
            # Add OPTIONS method for CORS
            resource.add_method("OPTIONS", apigateway.MockIntegration(
                integration_responses=[apigateway.IntegrationResponse(
                    status_code="204",
                    response_parameters={
                        "method.response.header.Access-Control-Allow-Headers": "'Content-Type,Authorization'",
                        "method.response.header.Access-Control-Allow-Origin": "'*'",
                        "method.response.header.Access-Control-Allow-Methods": "'POST,GET,OPTIONS'"
                    }
                )],
                request_templates={"application/json": "{ statusCode: 200 }"}
            ), method_responses=[apigateway.MethodResponse(
                status_code="204",
                response_parameters={
                    "method.response.header.Access-Control-Allow-Headers": True,
                    "method.response.header.Access-Control-Allow-Origin": True,
                    "method.response.header.Access-Control-Allow-Methods": True
                }
            )])
            
            # Add POST method
            resource.add_method("POST", auth_lambda_integration,
                method_responses=[apigateway.MethodResponse(
                    status_code="200",
                    response_parameters={
                        "method.response.header.Access-Control-Allow-Origin": True
                    }
                )]
            )
        
        # Add POST method to /chat (protected with authorization)
        chat_resource.add_method(
            "POST",
            chatbot_lambda_integration,
            authorizer=lambda_authorizer,
            method_responses=[
                apigateway.MethodResponse(
                    status_code="200",
                    response_parameters={
                        "method.response.header.Access-Control-Allow-Origin": True
                    }
                )
            ]
        )
        
        # Add GET method to /chat (protected with authorization)
        chat_resource.add_method(
            "GET",
            chatbot_lambda_integration,
            authorizer=lambda_authorizer,
            method_responses=[
                apigateway.MethodResponse(
                    status_code="200",
                    response_parameters={
                        "method.response.header.Access-Control-Allow-Origin": True
                    }
                )
            ]
        )
        
        # Add session management endpoints
        # POST /api/chat/sessions - Create new session
        sessions_resource.add_method(
            "POST",
            chatbot_lambda_integration,
            authorizer=lambda_authorizer,
            method_responses=[
                apigateway.MethodResponse(
                    status_code="200",
                    response_parameters={
                        "method.response.header.Access-Control-Allow-Origin": True
                    }
                )
            ]
        )
        
        # GET /api/chat/sessions - List sessions
        sessions_resource.add_method(
            "GET",
            chatbot_lambda_integration,
            authorizer=lambda_authorizer,
            method_responses=[
                apigateway.MethodResponse(
                    status_code="200",
                    response_parameters={
                        "method.response.header.Access-Control-Allow-Origin": True
                    }
                )
            ]
        )
        
        # GET /api/chat/sessions/{sessionId}/messages - Get session messages
        session_messages_resource.add_method(
            "GET",
            chatbot_lambda_integration,
            authorizer=lambda_authorizer,
            method_responses=[
                apigateway.MethodResponse(
                    status_code="200",
                    response_parameters={
                        "method.response.header.Access-Control-Allow-Origin": True
                    }
                )
            ]
        )
        
        # Add CORS preflight for sessions endpoints
        sessions_resource.add_method("OPTIONS", apigateway.MockIntegration(
            integration_responses=[apigateway.IntegrationResponse(
                status_code="204",
                response_parameters={
                    "method.response.header.Access-Control-Allow-Headers": "'Content-Type,Authorization'",
                    "method.response.header.Access-Control-Allow-Origin": "'*'",
                    "method.response.header.Access-Control-Allow-Methods": "'POST,GET,OPTIONS'"
                }
            )],
            request_templates={"application/json": "{ statusCode: 200 }"}
        ), method_responses=[apigateway.MethodResponse(
            status_code="204",
            response_parameters={
                "method.response.header.Access-Control-Allow-Headers": True,
                "method.response.header.Access-Control-Allow-Origin": True,
                "method.response.header.Access-Control-Allow-Methods": True
            }
        )])
        
        session_messages_resource.add_method("OPTIONS", apigateway.MockIntegration(
            integration_responses=[apigateway.IntegrationResponse(
                status_code="204",
                response_parameters={
                    "method.response.header.Access-Control-Allow-Headers": "'Content-Type,Authorization'",
                    "method.response.header.Access-Control-Allow-Origin": "'*'",
                    "method.response.header.Access-Control-Allow-Methods": "'GET,OPTIONS'"
                }
            )],
            request_templates={"application/json": "{ statusCode: 200 }"}
        ), method_responses=[apigateway.MethodResponse(
            status_code="204",
            response_parameters={
                "method.response.header.Access-Control-Allow-Headers": True,
                "method.response.header.Access-Control-Allow-Origin": True,
                "method.response.header.Access-Control-Allow-Methods": True
            }
        )])
        
        # Create CloudFront Distribution
        self.distribution = cloudfront.CloudFrontWebDistribution(
            self, "FrontendDistribution",
            comment="CloudFront distribution for React UI",
            default_root_object="index.html",
            price_class=cloudfront.PriceClass.PRICE_CLASS_100,
            origin_configs=[
                cloudfront.SourceConfiguration(
                    s3_origin_source=cloudfront.S3OriginConfig(
                        s3_bucket_source=frontend_bucket,
                        origin_access_identity=origin_access_identity
                    ),
                    behaviors=[
                        cloudfront.Behavior(
                            is_default_behavior=True,
                            compress=True,
                            allowed_methods=cloudfront.CloudFrontAllowedMethods.GET_HEAD,
                            viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS
                        )
                    ]
                ),
                cloudfront.SourceConfiguration(
                    custom_origin_source=cloudfront.CustomOriginConfig(
                        domain_name=self.api.rest_api_id + ".execute-api." + Stack.of(self).region + ".amazonaws.com",
                        origin_path="/prod",
                        http_port=80,
                        https_port=443,
                        origin_protocol_policy=cloudfront.OriginProtocolPolicy.HTTPS_ONLY
                    ),
                    behaviors=[
                        cloudfront.Behavior(
                            path_pattern="/api/*",
                            compress=True,
                            allowed_methods=cloudfront.CloudFrontAllowedMethods.ALL,
                            viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                            cached_methods=cloudfront.CloudFrontAllowedCachedMethods.GET_HEAD,
                            default_ttl=Duration.seconds(0),
                            min_ttl=Duration.seconds(0),
                            max_ttl=Duration.seconds(0)
                        )
                    ]
                )
            ]
        )
        
        
        # Outputs
        self.cloudfront_distribution_id_output = CfnOutput(
            self, "CloudFrontDistributionId",
            description="CloudFront Distribution ID for frontend invalidation",
            value=self.distribution.distribution_id,
            export_name=f"{Stack.of(self).stack_name}:CloudFrontDistributionId"
        )
        
        # Apply tags
        for key, value in tags.items():
            self.api.node.add_metadata(key, value)
            self.distribution.node.add_metadata(key, value)
        
