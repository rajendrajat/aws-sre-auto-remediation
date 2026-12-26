variable "aws_region" {
  description = "AWS region (locked to ap-south-1 under account SCP)"
  type        = string
  default     = "ap-south-1"
}

variable "instance_type" {
  description = "Free-tier eligible EC2 instance type"
  type        = string
  default     = "t3.micro"
}

variable "vpc_cidr" {
  description = "CIDR block for custom VPC"
  type        = string
  default     = "10.0.0.0/16"
}

variable "public_subnet_cidr" {
  description = "CIDR block for public subnet"
  type        = string
  default     = "10.0.1.0/24"
}

variable "private_subnet_cidr" {
  description = "CIDR block for private subnet"
  type        = string
  default     = "10.0.2.0/24"
}

variable "allowed_ip_cidr" {
  description = "Optional CIDR override (e.g. 1.2.3.4/32). Empty = auto-detect current public IP."
  type        = string
  default     = ""
}
