<template>
  <div>
    <DemoBanner
      :isDemo="currentAnalysis?.is_demo || store.isLlmDemo"
      message="AI Intelligence is unavailable. Configure Scrapingdog or another supported AI provider in backend/.env and set DEMO_MODE=false."
    />
    <BusinessSelectorBar :business="store.selectedBusiness" :businesses="store.businesses" layerRoute="ai" />

    <div class="mq-card mb-4">
      <form @submit.prevent="runAnalysis" class="columns is-vcentered">
        <div class="column is-9">
          <input
            v-model="focusQuestion"
            class="input"
            type="text"
            placeholder="Optional analytical focus (e.g., How does pricing compare to top-ranked competitors?)"
          />
        </div>
        <div class="column is-3">
          <button type="submit" class="button is-primary is-fullwidth" :disabled="generating" :class="{ 'is-loading': generating }">
            Generate AI Intelligence
          </button>
        </div>
      </form>
    </div>

    <div v-if="generating" class="notification is-info is-light" role="status">Generating the AI report from live sources. This can take up to 90 seconds.</div>

    <div v-if="loading" class="notification is-info is-light">Loading AI intelligence reports...</div>
    <div v-else-if="error" class="notification is-danger is-light">{{ error }}</div>

    <div v-else-if="!analyses.length" class="mq-empty">
      <p class="mb-3">No AI intelligence report generated yet for this business.</p>
      <button @click="runAnalysis" class="button is-primary" :disabled="generating" :class="{ 'is-loading': generating }">
        Generate Evidence-Based Report
      </button>
    </div>

    <template v-else-if="currentAnalysis">
      <div class="is-flex is-justify-content-space-between is-align-items-center mb-3" style="flex-wrap: wrap; gap: 0.5rem;">
        <div>
          <span class="mq-badge" :class="currentAnalysis.is_demo ? 'mq-badge-demo' : 'mq-badge-live'">
            {{ currentAnalysis.provider }} ({{ currentAnalysis.model }})
          </span>
          <span class="is-size-7 has-text-grey ml-2">Generated: {{ formatDate(currentAnalysis.created_at) }}</span>
        </div>
        <div v-if="analyses.length > 1" class="select is-small">
          <select v-model="selectedIndex">
            <option v-for="(a, idx) in analyses" :key="a.id" :value="idx">
              Report #{{ a.id }} ({{ formatDate(a.created_at) }})
            </option>
          </select>
        </div>
      </div>

      <div class="columns is-multiline">
        <div v-if="currentAnalysis.verified_facts?.length" class="column is-6">
          <div class="mq-card" style="border-left: 4px solid #059669; height: 100%;">
            <span class="mq-badge mq-badge-live mb-2">1. AI summary of observations — verify sources</span>
            <ul class="ml-4 is-size-7" style="list-style: disc;">
              <li v-for="(item, i) in currentAnalysis.verified_facts" :key="i" class="mb-2">
                {{ item.statement }}
                <span v-if="item.observation_ids?.length" class="has-text-grey">
                  [Snapshot IDs: {{ item.observation_ids.join(', ') }}]
                </span>
              </li>
            </ul>
          </div>
        </div>

        <div v-if="currentAnalysis.statistical_findings?.length" class="column is-6">
          <div class="mq-card" style="border-left: 4px solid #2563eb; height: 100%;">
            <span class="mq-badge mq-badge-info mb-2">2. Statistical Findings (Layer 2)</span>
            <ul class="ml-4 is-size-7" style="list-style: disc;">
              <li v-for="(item, i) in currentAnalysis.statistical_findings" :key="i" class="mb-2">
                {{ item.finding }}
              </li>
            </ul>
          </div>
        </div>

        <div v-if="currentAnalysis.ai_interpretations?.length" class="column" :class="currentAnalysis.verified_facts?.length ? 'is-6' : 'is-12'">
          <div class="mq-card" style="border-left: 4px solid #7c3aed; height: 100%;">
            <span class="mq-badge mq-badge-purple mb-2">3. AI Interpretations</span>
            <ul class="ml-4 is-size-7" style="list-style: disc;">
              <li v-for="(item, i) in currentAnalysis.ai_interpretations" :key="i" class="mb-2">
                <span style="white-space: pre-wrap">{{ item.interpretation }}</span>
                <div v-if="item.basis" class="has-text-grey">Basis: {{ item.basis }}</div>
                <div v-if="item.sources?.length" class="mt-2"><strong>Provider references:</strong><ul><li v-for="source in item.sources" :key="source.url"><a :href="source.url" target="_blank" rel="noopener noreferrer">{{ source.title }} ↗</a></li></ul></div>
              </li>
            </ul>
          </div>
        </div>

        <div v-if="currentAnalysis.uncertain_predictions?.length" class="column is-6">
          <div class="mq-card" style="border-left: 4px solid #d97706; height: 100%;">
            <span class="mq-badge mq-badge-demo mb-2">4. Uncertain Predictions</span>
            <ul class="ml-4 is-size-7" style="list-style: disc;">
              <li v-for="(item, i) in currentAnalysis.uncertain_predictions" :key="i" class="mb-2">
                <strong>{{ item.prediction }}</strong>
                <div class="has-text-grey">Confidence: {{ item.confidence }} · {{ item.caveat }}</div>
              </li>
            </ul>
          </div>
        </div>

        <div v-if="currentAnalysis.recommendations?.length" class="column is-12">
          <div class="mq-card">
            <h3 class="title is-5 mb-3">Evidence-Linked Recommendations</h3>
            <div v-for="(rec, i) in currentAnalysis.recommendations" :key="i" class="mb-3 pb-3" style="border-bottom: 1px solid #f1f5f9;">
              <div class="is-flex is-justify-content-space-between is-align-items-center">
                <strong>{{ rec.title }}</strong>
                <span class="mq-badge mq-badge-info">Priority: {{ rec.priority }}</span>
              </div>
              <p class="is-size-7 mt-1">{{ rec.action }}</p>
              <p class="is-size-7 has-text-grey mt-1">
                Evidence: {{ rec.evidence_summary }}
                <span v-if="rec.supporting_observation_ids?.length">
                  (Obs IDs: {{ rec.supporting_observation_ids.join(', ') }})
                </span>
              </p>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useMarketIQStore } from '../../stores/marketiq'
import DemoBanner from '../marketiq/DemoBanner.vue'
import BusinessSelectorBar from '../marketiq/BusinessSelectorBar.vue'

const route = useRoute()
const store = useMarketIQStore()
const analyses = ref([])
const selectedIndex = ref(0)
const focusQuestion = ref('')
const loading = ref(true)
const generating = ref(false)
const error = ref(null)

const currentAnalysis = computed(() => analyses.value[selectedIndex.value] || null)
const formatDate = (iso) => (iso ? new Date(iso).toLocaleString() : '—')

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
    analyses.value = await store.fetchAIAnalyses(targetId)
    selectedIndex.value = 0
    if (!analyses.value.length && String(store.selectedBusiness?.id) === String(targetId)) {
      await runAnalysis(targetId)
    }
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  } finally {
    loading.value = false
  }
}

const runAnalysis = async (businessId = store.selectedBusiness?.id) => {
  // Click events can also invoke this handler directly.
  if (typeof businessId !== 'string' && typeof businessId !== 'number') businessId = store.selectedBusiness?.id
  if (!businessId) return
  generating.value = true
  error.value = null
  try {
    const created = await store.generateAIAnalysis(businessId, focusQuestion.value || null)
    if (String(store.selectedBusiness?.id) === String(businessId)) {
      analyses.value = [created, ...analyses.value]
      selectedIndex.value = 0
    }
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  } finally {
    generating.value = false
  }
}

watch(() => route.params.id, load)
onMounted(load)
</script>
