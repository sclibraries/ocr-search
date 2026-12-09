require 'net/http'
require 'uri'

module OcrPilot
  # Builds and executes requests to the OCR search API.
  module SearchClient
    SEARCH_PARAMETERS = %w[q series year_from year_to collection item sort page per_page].freeze
    ITEM_PARAMETERS = %w[pages_page pages_per_page page_number canvas].freeze
    ITEM_ID = /\A[a-z0-9-]{1,64}\z/.freeze

    def self.uri(endpoint, parameters = {})
      uri = search_endpoint(endpoint)
      query = parameters.each_with_object({}) do |(key, value), result|
        name = key.to_s
        next unless SEARCH_PARAMETERS.include?(name)
        next if value.nil? || value.to_s.empty?

        result[name] = value.to_s
      end
      uri.query = URI.encode_www_form(query)
      uri
    end

    def self.item_uri(endpoint, id, parameters = {})
      validate_item_id(id)

      uri = search_endpoint(endpoint)
      set_item_path(uri, id)
      uri.query = item_query(parameters)
      uri
    end

    def self.validate_item_id(id)
      raise ArgumentError, 'Invalid item identifier' unless ITEM_ID.match?(id.to_s)
    end
    private_class_method :validate_item_id

    def self.set_item_path(uri, id)
      raise IOError, 'Search endpoint must end in /search' unless uri.path.match?(%r{/search\z})

      uri.path = uri.path.sub(/search\z/, "items/#{id}")
    end
    private_class_method :set_item_path

    def self.item_query(parameters)
      query = parameters.each_with_object({}) do |(key, value), result|
        name = key.to_s
        next unless ITEM_PARAMETERS.include?(name)
        next if value.nil? || value.to_s.empty?

        result[name] = value.to_s
      end
      query.empty? ? nil : URI.encode_www_form(query)
    end
    private_class_method :item_query

    def self.get(endpoint, parameters = {})
      request(uri(endpoint, parameters))
    end

    def self.get_item(endpoint, id, parameters = {})
      request(item_uri(endpoint, id, parameters))
    end

    def self.search_endpoint(endpoint)
      uri = URI(endpoint)
      raise IOError, 'Search endpoint is not configured' unless %w[http https].include?(uri.scheme) && uri.host

      uri
    end
    private_class_method :search_endpoint

    def self.request(uri)
      Net::HTTP.start(uri.host, uri.port, use_ssl: uri.scheme == 'https', open_timeout: 3, read_timeout: 8) do |http|
        http.get(uri.request_uri)
      end
    end
    private_class_method :request
  end
end
