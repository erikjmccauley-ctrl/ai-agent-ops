output "function_url" {
  description = "Lambda Function URL (direct)"
  value       = aws_lambda_function_url.this.function_url
}

output "api_url" {
  description = "API Gateway HTTPS endpoint (use this for the frontend)"
  value       = aws_apigatewayv2_stage.this.invoke_url
}

output "lambda_arn" {
  description = "Lambda function ARN"
  value       = aws_lambda_function.this.arn
}
