# Place your GitHub App private key (.pem file) in this directory.
# Example: private-key.pem
#
# Then set in .env:
#   GITHUB_APP_PRIVATE_KEY_PATH=/app/keys/private-key.pem
#
# This directory is bind-mounted into Docker containers as read-only.
# The .pem file is git-ignored via .gitignore.
