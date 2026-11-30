<template>
  <div>
    <DemoBanner :isDemo="store.isSerpDemo" />

    <div class="columns is-vcentered mb-4">
      <div class="column">
        <h1 class="title is-3 mb-1">MarketIQ Executive Dashboard</h1>
        <p class="subtitle is-6 has-text-grey">
          Evidence-based multi-industry business intelligence powered by SERP discovery, statistical modeling, AI synthesis, and scholarly research.
        </p>
      </div>
      <div class="column is-narrow">
        <div class="buttons">
          <router-link to="/discover" class="button is-primary">Discover Businesses</router-link>
          <router-link to="/businesses" class="button is-light">Browse Directory</router-link>
        </div>
      </div>
    </div>

    <div v-if="loading" class="notification is-info is-light">Loading dashboard metrics...</div>
    <div v-else-if="error" class="notification is-danger is-light">{{ error }}</div>

    <template v-else-if="overview">
      <div class="mq-kpi-grid mb-5">
        <div class="mq-kpi-card">
          <div class="mq-kpi-label">Discovered Businesses</div>
          <div class="mq-kpi-value">{{ overview.kpis.total_businesses }}</div>
          <div class="mq-kpi-sub">
            {{ overview.kpis.live_businesses }} live · {{ overview.kpis.demo_businesses }} demo
          </div>
        </div>
        <div class="mq-kpi-card">
          <div class="mq-kpi-label">SERP Snapshots</div>
          <div class="mq-kpi-value">{{ overview.kpis.total_snapshots }}</div>
          <div class="mq-kpi-sub">Timestamped search observations</div>
        </div>
        <div class="mq-kpi-card">
          <div class="mq-kpi-label">Price Observations</div>
          <div class="mq-kpi-value">{{ overview.kpis.total_price_observations }}</div>
          <div class="mq-kpi-sub">Publicly observed prices</div>
        </div>
        <div class="mq-kpi-card">
          <div class="mq-kpi-label">AI Intelligence Reports</div>
          <div class="mq-kpi-value">{{ overview.kpis.total_ai_analyses }}</div>
          <div class="mq-kpi-sub">Provider: {{ overview.mode.llm.provider }}</div>
        </div>
        <div class="mq-kpi-card">
          <div class="mq-kpi-label">Scholarly Papers</div>
          <div class="mq-kpi-value">{{ overview.kpis.total_research_papers }}</div>
          <div class="mq-kpi-sub">OpenAlex / Semantic Scholar</div>
        </div>
      </div>

      <div class="columns is-multiline">
        <!-- Quick Discovery Card -->
        <div class="column is-5">
          <div class="mq-card" style="height: 100%;">
            <h3 class="title is-5 mb-3">Quick Market Discovery</h3>
            <form @submit.prevent="quickDiscover">
              <div class="field">
                <label class="label is-small">Industry</label>
                <div class="control">
                  <div class="select is-fullwidth">
                    <select v-model="quickForm.industry">
                      <option v-for="ind in store.industries" :key="ind.id" :value="ind.slug">
                        {{ ind.name }}
                      </option>
                    </select>
                  </div>
                </div>
              </div>
              <div class="field">
                <label class="label is-small">Location</label>
                <div class="control">
                  <div class="select is-fullwidth">
                    <select v-model="quickForm.location">
                      <option v-for="loc in store.locations" :key="loc.id" :value="loc.name">
                        {{ loc.name }}
                      </option>
                    </select>
                  </div>
                </div>
              </div>
              <div class="field">
                <label class="label is-small">Optional Search Terms</label>
                <div class="control">
                  <input v-model="quickForm.search_terms" class="input" type="text" placeholder="e.g., boutique, affordable, luxury" />
                </div>
              </div>
              <button type="submit" class="button is-primary is-fullwidth" :class="{ 'is-loading': discovering }">
                Run Discovery &amp; Build Profiles
              </button>
            </form>
            <p v-if="discoverMsg" class="notification is-success is-light mt-3 is-size-7">{{ discoverMsg }}</p>
          </div>
        </div>

        <!-- Industry & Location Coverage -->
        <div class="column is-7">
          <div class="mq-card" style="height: 100%;">
            <h3 class="title is-5 mb-3">Coverage by Industry &amp; City</h3>
            <div ref="coverageChart" style="height: 290px;"></div>
          </div>
        </div>

        <!-- Recent Discovered Businesses -->
        <div class="column is-7">
          <div class="mq-card">
            <div class="is-flex is-justify-content-space-between is-align-items-center mb-3">
              <h3 class="title is-5 mb-0">Recent Businesses</h3>
              <router-link to="/businesses" class="is-size-7">View all &rarr;</router-link>
            </div>
            <div v-if="store.businesses.length === 0" class="mq-empty">
              No businesses discovered yet. Use Quick Market Discovery to start.
            </div>
            <div v-else class="table-container">
              <table class="table is-fullwidth is-hoverable is-size-7">
                <thead>
                  <tr>
                    <th>Business</th>
                    <th>Industry / City</th>
                    <th>Rank</th>
                    <th>Visibility</th>
                    <th>Source</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="b in store.businesses.slice(0, 6)" :key="b.id">
                    <td>
                      <router-link :to="`/businesses/${b.id}`" class="has-text-weight-semibold">
                        {{ b.name }}
                      </router-link>
                    </td>
                    <td>{{ b.industry_name }} · {{ b.city }}</td>
                    <td>{{ b.latest_rank ? `#${b.latest_rank}` : '—' }}</td>
                    <td>{{ b.latest_visibility !== null ? `${b.latest_visibility}/100` : '—' }}</td>
                    <td>
                      <span class="mq-badge" :class="b.is_demo ? 'mq-badge-demo' : 'mq-badge-live'">
                        {{ b.is_demo ? 'DEMO' : 'LIVE' }}
                      </span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <!-- Recent Collection Jobs -->
        <div class="column is-5">
          <div class="mq-card">
            <div class="is-flex is-justify-content-space-between is-align-items-center mb-3">
              <h3 class="title is-5 mb-0">Recent Collection Jobs</h3>
              <router-link to="/history" class="is-size-7">Full log &rarr;</router-link>
            </div>
            <div v-if="overview.recent_jobs.length === 0" class="mq-empty">
              No collection runs recorded yet.
            </div>
            <div v-else>
              <div v-for="j in overview.recent_jobs.slice(0, 5)" :key="j.id" class="mb-2 pb-2" style="border-bottom: 1px solid #f1f5f9;">
                <div class="is-flex is-justify-content-space-between is-align-items-center">
                  <strong class="is-size-7">{{ j.query_text || j.job_type }}</strong>
                  <span class="mq-badge" :class="j.status === 'failed' ? 'mq-badge-danger' : (j.is_demo ? 'mq-badge-demo' : 'mq-badge-live')">
                    {{ j.status }}
                  </span>
                </div>
                <p class="is-size-7 has-text-grey">
                  {{ j.provider }} · {{ j.items_found }} found · {{ formatDate(j.created_at) }}
                </p>
              </div>
            </div>
          </div>
        </div>

        <div class="column is-12">
          <router-link to="/device" class="mq-device-dashboard is-block" style="text-decoration: none;">
            <div>
              <span class="mq-badge mq-badge-live">EDGE DEVICE</span>
              <h3 class="title is-5 mt-3 mb-1">Raspberry Pi Zero 2 W</h3>
              <p class="is-size-7 mb-0">Monitor the collection scheduler, host heartbeat, storage and the MarketIQ edge-data flow.</p>
            </div>
            <span class="mq-pi-mark mq-pi-mark-small">π</span>
          </router-link>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { ref, onMounted, nextTick } from 'vue'
import Plotly from 'plotly.js-dist-min'
import { useMarketIQStore } from '../../stores/marketiq'
import DemoBanner from '../marketiq/DemoBanner.vue'

const store = useMarketIQStore()
const loading = ref(true)
const error = ref(null)
const discovering = ref(false)
const discoverMsg = ref('')
const coverageChart = ref(null)
const overview = ref(null)

const quickForm = ref({
  industry: 'restaurants',
  location: 'Jaipur, India',
  search_terms: '',
})

const formatDate = (iso) => (iso ? new Date(iso).toLocaleString() : '—')

const renderCoverageChart = () => {
  if (!coverageChart.value || !overview.value) return
  const inds = overview.value.industries_breakdown || []
  Plotly.newPlot(
    coverageChart.value,
    [
      {
        x: inds.map((i) => i.name.split('&')[0].trim()),
        y: inds.map((i) => i.business_count),
        type: 'bar',
        marker: { color: '#2563eb' },
      },
    ],
    {
      margin: { t: 20, r: 20, b: 65, l: 40 },
      paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)', font: { color: '#bac7dd' },
      xaxis: { tickangle: -20 },
      yaxis: { title: 'Businesses', dtick: 1 },
      autosize: true,
    },
    { responsive: true, displayModeBar: false }
  )
}

const loadDashboard = async () => {
  loading.value = true
  error.value = null
  try {
    await Promise.all([store.fetchReferenceData(), store.fetchBusinesses()])
    overview.value = await store.fetchOverview()
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  } finally {
    loading.value = false
    await nextTick()
    renderCoverageChart()
  }
}

const quickDiscover = async () => {
  discovering.value = true
  discoverMsg.value = ''
  try {
    const res = await store.discoverBusinesses({
      industry: quickForm.value.industry,
      location: quickForm.value.location,
      search_terms: quickForm.value.search_terms || null,
      max_queries: 3,
    })
    discoverMsg.value = `Discovered ${res.businesses.length} businesses (${res.new_businesses_created} new, ${res.deduplicated_matches} deduplicated) via ${res.provider}.`
    overview.value = await store.fetchOverview()
    await nextTick()
    renderCoverageChart()
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  } finally {
    discovering.value = false
  }
}

onMounted(loadDashboard)
</script>
