variable "cluster_name" {
  type        = string
  description = "Name of the local kind cluster"
  default     = "atlas"
}

variable "ingress_port" {
  type        = number
  description = "Host port that forwards to ingress NodePort 30080"
  default     = 8080
}
