variable "name" { type = string }
variable "environment" { type = string }
variable "tags" { type = map(string) }
variable "subnet_ids" { type = list(string) }
variable "security_group_ids" { type = list(string) }
variable "kms_key_arn" { type = string }

variable "instance_class" {
  type    = string
  default = "db.t3.micro"
}

variable "multi_az" {
  type    = bool
  default = false
}

variable "engine_version" {
  type    = string
  default = "15"
}
