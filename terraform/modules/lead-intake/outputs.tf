output "function_url" {
  description = "Lead intake Lambda Function URL (direct — for debugging only)"
  value       = aws_lambda_function_url.this.function_url
}

output "api_url" {
  description = "Lead intake API Gateway URL — register this in Meta/Google and your website form"
  value       = aws_apigatewayv2_stage.this.invoke_url
}

output "lambda_arn" {
  description = "Lambda function ARN"
  value       = aws_lambda_function.this.arn
}
