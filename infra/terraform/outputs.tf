output "cluster_context" {
  value = kind_cluster.this.context_name
}

output "registry_address" {
  value = "localhost:5001"
}
