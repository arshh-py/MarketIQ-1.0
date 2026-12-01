<template>
  <div>
    <h1 class="title is-3 mb-1">API Settings &amp; Data Providers</h1>
    <p class="subtitle is-6 has-text-grey mb-4">
      All API credentials are stored securely in backend environment variables (<code>.env</code>) and never exposed to the browser.
    </p>

    <div v-if="loading" class="notification is-info is-light">Loading provider status...</div>

    <template v-else-if="settings">
      <div class="columns is-multiline mb-4">
        <div class="column is-4">
          <div class="mq-card">
            <div class="is-flex is-justify-content-space-between is-align-items-center mb-2">
              <strong>SERP Provider</strong>
              <span class="mq-badge" :class="settings.serp.is_demo ? 'mq-badge-demo' : 'mq-badge-live'">
                {{ settings.serp.is_demo ? 'DEMO MODE' : settings.serp.provider }}
              </span>
            </div>
            <ul class="is-size-7">
              <li>Scrapingdog Key: {{ settings.serp.scrapingdog_configured ? 'Configured' : 'Not set' }}</li>
              <li>SpaceSERP Key: {{ settings.serp.spaceserp_configured ? 'Configured' : 'Not set' }}</li>
              <li>Serper Key: {{ settings.serp.serper_configured ? 'Configured' : 'Not set' }}</li>
              <li>SerpApi Key: {{ settings.serp.serpapi_configured ? 'Configured' : 'Not set' }}</li>
              <li>Grepwords Key: {{ settings.serp.grepwords_configured ? 'Configured' : 'Not set' }}</li>
            </ul>
          </div>
        </div>

        <div class="column is-4">
          <div class="mq-card">
            <div class="is-flex is-justify-content-space-between is-align-items-center mb-2">
              <strong>AI / LLM Intelligence</strong>
              <span class="mq-badge" :class="settings.llm.is_demo ? 'mq-badge-demo' : 'mq-badge-live'">
                {{ settings.llm.is_demo ? 'UNAVAILABLE' : settings.llm.provider }}
              </span>
            </div>
            <ul class="is-size-7">
              <li>Configured Provider: {{ settings.llm.configured_provider }}</li>
              <li>Model: {{ settings.llm.model }}</li>
              <li>API Key: {{ settings.llm.api_key_configured ? 'Configured' : 'Not set' }}</li>
            </ul>
          </div>
        </div>

        <div class="column is-4">
          <div class="mq-card">
            <div class="is-flex is-justify-content-space-between is-align-items-center mb-2">
              <strong>Scholarly Research &amp; DB</strong>
              <span class="mq-badge mq-badge-live">{{ settings.research.provider }}</span>
            </div>
            <ul class="is-size-7">
              <li>OpenAlex: Active (no key required)</li>
              <li>Semantic Scholar Key: {{ settings.research.semantic_scholar_key_configured ? 'Configured' : 'Optional' }}</li>
              <li>Database Backend: {{ settings.database_backend }}</li>
              <li>Google Search Console: {{ settings.gsc.configured ? 'Configured' : 'Not set' }}</li>
            </ul>
          </div>
        </div>
      </div>

      <div class="mq-card mb-4">
        <div class="is-flex is-justify-content-space-between is-align-items-center mb-3">
          <h3 class="title is-5 mb-0">Live Connectivity Diagnostics</h3>
          <button @click="runTest" class="button is-primary is-small" :class="{ 'is-loading': testing }">
            Test External Connectivity
          </button>
        </div>
        <pre v-if="connectivity" class="is-size-7 p-3" style="background: #0f172a; color: #e2e8f0; border-radius: 8px;">{{ JSON.stringify(connectivity, null, 2) }}</pre>
        <p v-else class="is-size-7 has-text-grey">Click "Test External Connectivity" to verify OpenAlex and configured provider readiness.</p>
      </div>

      <div class="mq-card">
        <h3 class="title is-5 mb-3">Registered Data Sources &amp; Provenance</h3>
        <table class="table is-fullwidth is-striped is-size-7">
          <thead>
            <tr>
              <th>Code</th>
              <th>Name</th>
              <th>Type</th>
              <th>Mode</th>
              <th>Endpoint</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="ds in store.dataSources" :key="ds.id">
              <td><code>{{ ds.code }}</code></td>
              <td>{{ ds.name }}</td>
              <td>{{ ds.source_type }}</td>
              <td>
                <span class="mq-badge" :class="ds.is_demo ? 'mq-badge-demo' : 'mq-badge-live'">
                  {{ ds.is_demo ? 'DEMO' : 'REAL / EXTERNAL' }}
                </span>
              </td>
              <td>{{ ds.provider_url }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useMarketIQStore } from '../../stores/marketiq'

const store = useMarketIQStore()
const settings = ref(null)
const loading = ref(true)
const testing = ref(false)
const connectivity = ref(null)

const runTest = async () => {
  testing.value = true
  try {
    connectivity.value = await store.testConnectivity()
  } finally {
    testing.value = false
  }
}

onMounted(async () => {
  try {
    settings.value = await store.fetchSettings()
    await store.fetchDataSources()
  } finally {
    loading.value = false
  }
})
</script>
