# Deploys the RAG app container and a Prometheus instance that scrapes it.
class rag_app (
  String  $image,
  String  $tag,
  Integer $port            = 8000,
  Integer $prometheus_port = 9090,
) {
  include docker

  file { '/etc/rag':
    ensure => directory,
    mode   => '0755',
  }

  file { '/etc/rag/prometheus.yml':
    ensure  => file,
    content => epp('rag_app/prometheus.yml.epp', { 'port' => $port }),
    notify  => Docker::Run['prometheus'],
  }

  docker::image { $image:
    image_tag => $tag,
    require   => Class['docker'],
  }

  docker::run { 'rag-app':
    image           => "${image}:${tag}",
    ports           => ["${port}:8000"],
    restart_service => true,
    subscribe       => Docker::Image[$image],   # tag change => container recreated
  }

  docker::run { 'prometheus':
    image   => 'prom/prometheus:v2.54.1',
    volumes => ['/etc/rag/prometheus.yml:/etc/prometheus/prometheus.yml:ro'],
    net     => 'host',
    require => File['/etc/rag/prometheus.yml'],
  }
}
