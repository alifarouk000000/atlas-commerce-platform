resource "kind_cluster" "this" {
  name            = var.cluster_name
  node_image      = "kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5"
  kubeconfig_path = pathexpand("~/.kube/config")
  wait_for_ready  = true

  kind_config {
    kind        = "Cluster"
    api_version = "kind.x-k8s.io/v1alpha4"

    node {
      role = "control-plane"

      extra_port_mappings {
        container_port = 30080
        host_port      = var.ingress_port
        listen_address = "127.0.0.1"
      }

      extra_mounts {
        host_path      = abspath("${path.module}/registry-certs")
        container_path = "/etc/containerd/certs.d/localhost_5001_"
        read_only      = true
      }
    }
  }
}
