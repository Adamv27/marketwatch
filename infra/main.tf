terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region     = "us-east-1"
  access_key = var.aws_access_key
  secret_key = var.aws_secret_key
}

variable "aws_access_key" {}
variable "aws_secret_key" {}

resource "aws_security_group" "ec2_sg" {
  name_prefix = "ec2-mongo-sg-"

  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    from_port   = 27017
    to_port     = 27017
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_instance" "app_server" {
  ami                    = "ami-077b630ef539aa0b5" # Amazon Linux 2 (update region as needed)
  instance_type          = "t3.micro"
  vpc_security_group_ids = [aws_security_group.ec2_sg.id]

  user_data = <<-EOF
              #!/bin/bash
              yum update -y
              amazon-linux-extras install -y mongodb4.0
              systemctl start mongod
              systemctl enable mongod

              # Example: run your code from GitHub or local S3
              cd /home/ec2-user
              git clone https://github.com/yourusername/yourrepo.git
              cd yourrepo
              nohup python3 app.py > app.log 2>&1 &
              EOF

  tags = {
    Name = "EC2-Mongo-Server"
  }
}

output "public_ip" {
  value = aws_instance.app_server.public_ip
}

