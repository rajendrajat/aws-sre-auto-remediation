#!/bin/bash
set -euxo pipefail

# Install Ansible and Git so the server can be configured cleanly via our Ansible playbook
apt-get update -y
apt-get install -y ansible git
