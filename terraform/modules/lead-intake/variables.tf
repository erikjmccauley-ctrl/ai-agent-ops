variable "name" { type = string }
variable "environment" { type = string }
variable "tags" { type = map(string) }
variable "subnet_ids" { type = list(string) }
variable "security_group_ids" { type = list(string) }
variable "db_secret_arn" { type = string }
variable "db_host" { type = string }
variable "db_port" {
  type    = number
  default = 5432
}
variable "db_name" {
  type    = string
  default = "crm"
}
variable "kms_key_arn" { type = string }
