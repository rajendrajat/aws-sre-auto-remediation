terraform {
  backend "s3" {
    bucket       = "rajendra-sre-tfstate-590434739955"
    key          = "aws-sre-auto-remediation/terraform.tfstate"
    region       = "ap-south-1"
    encrypt      = true
    use_lockfile = true
  }
}
