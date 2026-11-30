<template>
  <div>
    <DemoBanner :isDemo="store.selectedBusiness?.is_demo" />
    <BusinessSelectorBar :business="store.selectedBusiness" :businesses="store.businesses" layerRoute="research" />

    <div class="mq-card mb-4">
      <form @submit.prevent="discoverPapers" class="columns is-vcentered is-multiline">
        <div class="column is-6">
          <label class="label is-small">Scholarly Search Query (Optional)</label>
          <input
            v-model="query"
            class="input is-small"
            type="text"
            placeholder="Default: industry + local search visibility, reviews & pricing"
          />
        </div>
        <div class="column is-3">
          <label class="label is-small">Academic Source</label>
          <div class="select is-small is-fullwidth">
            <select v-model="provider">
              <option value="openalex">OpenAlex (Open API)</option>
              <option value="semantic_scholar">Semantic Scholar</option>
              <option value="crossref">Crossref</option>
            </select>
          </div>
        </div>
        <div class="column is-3">
          <label class="label is-small">&nbsp;</label>
          <button type="submit" class="button is-primary is-small is-fullwidth" :disabled="searching" :class="{ 'is-loading': searching }">
            Search Real Scholarly Papers
          </button>
        </div>
      </form>
    </div>

    <div v-if="loading" class="notification is-info is-light">Loading scholarly findings...</div>
    <div v-if="searching" class="notification is-info is-light" role="status">Searching academic sources. If the selected source is unavailable, Crossref will be tried.</div>
    <div v-if="error" class="notification is-danger is-light">{{ error }}</div>
    <div v-if="notice" class="notification is-warning is-light">{{ notice }}</div>

    <div v-if="!loading && !searching && !error && !findings.length" class="mq-empty">
      <p class="mb-3">
        No academic papers fetched yet for this business. MarketIQ searches scholarly sources and never fabricates citations.
      </p>
      <button @click="discoverPapers" class="button is-primary is-small" :class="{ 'is-loading': searching }">
        Fetch Academic Research Now
      </button>
    </div>

    <div v-for="f in findings" :key="f.id" class="mq-card mb-4">
      <div class="is-flex is-justify-content-space-between is-align-items-flex-start mb-2" style="gap: 1rem; flex-wrap: wrap;">
        <div>
          <span class="mq-badge mq-badge-info mr-2">{{ f.source_api }}</span>
          <span class="mq-badge" :class="f.support_level === 'direct_contextual_alignment' ? 'mq-badge-live' : 'mq-badge-demo'">
            {{ f.support_level }}
          </span>
          <h3 class="title is-5 mt-2 mb-1">{{ f.title }}</h3>
          <p class="is-size-7 has-text-grey">
            {{ (f.authors || []).join(', ') || 'Authors unavailable' }}
            · {{ f.publication_year || 'n.d.' }}
            <span v-if="f.venue"> · {{ f.venue }}</span>
            <span v-if="f.citation_count !== null"> · Citations: {{ f.citation_count }}</span>
          </p>
        </div>
        <a v-if="f.url || f.doi" :href="f.url || f.doi" target="_blank" rel="noopener noreferrer" class="button is-small is-link is-light">
          Original Paper &nearr;
        </a>
      </div>

      <p v-if="f.abstract" class="is-size-7 mb-3">
        <strong>Abstract:</strong> {{ f.abstract }}
      </p>

      <div class="columns is-size-7">
        <div class="column is-4">
          <div class="p-3 mq-research-note">
            <strong>Extracted Finding</strong>
            <p class="mt-1">{{ f.extracted_finding }}</p>
          </div>
        </div>
        <div class="column is-4">
          <div class="p-3 mq-research-note">
            <strong>Comparison with MarketIQ Observations</strong>
            <p class="mt-1">{{ f.marketiq_comparison }}</p>
          </div>
        </div>
        <div class="column is-4">
          <div class="p-3 mq-research-note">
            <strong>Evidence-Backed Recommendation</strong>
            <p class="mt-1">{{ f.evidence_recommendation }}</p>
          </div>
        </div>
      </div>

      <p class="is-size-7 has-text-grey mt-2">
        <strong>Citation:</strong> {{ f.citation_text }}
      </p>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useMarketIQStore } from '../../stores/marketiq'
import DemoBanner from '../marketiq/DemoBanner.vue'
import BusinessSelectorBar from '../marketiq/BusinessSelectorBar.vue'

const route = useRoute()
const store = useMarketIQStore()
const findings = ref([])
const query = ref('')
const provider = ref('openalex')
const loading = ref(true)
const searching = ref(false)
const error = ref(null)
const notice = ref('')

const load = async () => {
  loading.value = true
  error.value = null
  try {
    await Promise.all([store.fetchSettings(), store.fetchBusinesses()])
    const targetId = route.params.id || store.businesses[0]?.id
    if (!targetId) {
      error.value = 'No businesses available yet.'
      return
    }
    await store.fetchBusinessProfile(targetId)
    findings.value = await store.fetchResearchIntelligence(targetId)
    if (!findings.value.length && String(store.selectedBusiness?.id) === String(targetId)) {
      await discoverPapers(targetId)
    }
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  } finally {
    loading.value = false
  }
}

const discoverPapers = async (businessId = store.selectedBusiness?.id) => {
  if (typeof businessId !== 'string' && typeof businessId !== 'number') businessId = store.selectedBusiness?.id
  if (!businessId) return
  searching.value = true
  error.value = null
  notice.value = ''
  try {
    const res = await store.discoverResearch(businessId, {
      query: query.value || null,
      provider: provider.value,
      max_papers: 5,
    })
    if (String(store.selectedBusiness?.id) === String(businessId)) {
      findings.value = res.findings
      notice.value = res.warning || (res.papers_found === 0 ? 'No new papers found. Try a broader query.' : '')
    }
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  } finally {
    searching.value = false
  }
}

watch(() => route.params.id, load)
onMounted(load)
</script>
