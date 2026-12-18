variable "region" {
  type    = string
  default = "us-east-1"
}

variable "alert_email" {
  type        = string
  description = "Address subscribed to the security alert topic (must confirm the subscription)."
}

variable "ticket_regex" {
  type        = string
  default     = "^[A-Z][A-Z0-9]+-[0-9]+$"
  description = "Format of a valid ticket ID carried in SourceIdentity."
}

variable "business_tz" {
  type    = string
  default = "America/New_York"
}

variable "business_start_hour" {
  type    = number
  default = 8
}

variable "business_end_hour" {
  type    = number
  default = 19
}
