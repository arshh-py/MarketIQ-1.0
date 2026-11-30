<template>
  <div>
    <DemoBanner :isDemo="data?.is_demo || store.isSerpDemo" />
    <BusinessSelectorBar :business="store.selectedBusiness" :businesses="store.businesses" layerRoute="statistical" />

    <div class="mq-card mb-4">
      <div class="columns is-vcentered is-multiline">
        <div class="column is-3">
          <label class="label is-small">Start Date</label>
          <input v-model="filters.start_date" type="date" class="input is-small" @change="loadStats" />
        </div>
        <div class="column is-3">
          <label class="label is-small">End Date</label>
          <input v-model="filters.end_date" type="date" class="input is-small" @change="loadStats" />
        </div>
        <div class="column is-4">
          <label class="label is-small">Query Filter</label>
          <div class="select is-small is-fullwidth">
            <select v-model="filters.query" @change="loadStats">
              <option value="">Most observed query (default)</option>
              <option v-for="q in data?.filters?.available_queries || []" :key="q" :value="q">{{ q }}</option>
            </select>
          </div>
        </div>
        <div class="column is-2">
          <label class="label is-small">&nbsp;</label>
          <button @click="clearFilters" class="button is-small is-light is-fullwidth">Reset</button>
        </div>
      </div>
    </div>

    <div v-if="loading" class="notification is-info is-light">Computing Layer 2 Statistical Analytics...</div>
    <div v-else-if="error" class="notification is-danger is-light">{{ error }}</div>

    <template v-else-if="data">
      <p class="is-size-7 has-text-grey mb-3">Trend shown for one query: {{ data.filters.query || 'No query available' }}. Collect more cycles to compare the same query over time.</p>
      <div class="mq-kpi-grid mb-4">
        <div class="mq-kpi-card">
          <div class="mq-kpi-label">Observations</div>
          <div class="mq-kpi-value">{{ data.snapshot_count }}</div>
          <div class="mq-kpi-sub">Timestamped SERP points</div>
        </div>
        <div class="mq-kpi-card">
          <div class="mq-kpi-label">Visibility Growth</div>
          <div class="mq-kpi-value">
            {{ data.summary.visibility_growth_pct !== null ? `${data.summary.visibility_growth_pct > 0 ? '+' : ''}${data.summary.visibility_growth_pct}%` : 'N/A' }}
          </div>
          <div class="mq-kpi-sub">1st half vs 2nd half</div>
        </div>
        <div class="mq-kpi-card">
          <div class="mq-kpi-label">Rank Improvement</div>
          <div class="mq-kpi-value">
            {{ data.summary.rank_improvement_pct !== null ? `${data.summary.rank_improvement_pct > 0 ? '+' : ''}${data.summary.rank_improvement_pct}%` : 'N/A' }}
          </div>
          <div class="mq-kpi-sub">Positive = closer to #1</div>
        </div>
        <div class="mq-kpi-card">
          <div class="mq-kpi-label">Outliers Detected</div>
          <div class="mq-kpi-value">{{ data.outliers.length }}</div>
          <div class="mq-kpi-sub">Z-score &amp; IQR fence check</div>
        </div>
      </div>

      <div v-if="!data.series.length || !data.series.some(point => point.rank_position !== null || point.visibility_score !== null)" class="mq-empty mb-4">
        No ranked SERP observations are available for this query yet. Local listings may not provide an organic rank; collect more cycles or choose a ranked query.
      </div>
      <div v-else class="columns is-multiline">
        <div class="column is-6">
          <div class="mq-card">
            <h3 class="title is-6 mb-2">SERP Rank History &amp; Moving Averages</h3>
            <div ref="rankChart" style="height: 310px;"></div>
          </div>
        </div>
        <div class="column is-6">
          <div class="mq-card">
            <h3 class="title is-6 mb-2">Visibility Trend &amp; Moving Averages</h3>
            <div ref="visChart" style="height: 310px;"></div>
          </div>
        </div>
      </div>

      <!-- Outliers -->
      <div class="mq-card mb-4">
        <h3 class="title is-5 mb-2">Detected Outliers (Z-Score &amp; IQR)</h3>
        <div v-if="!data.outliers.length" class="is-size-7 has-text-grey">
          No statistical outliers detected in the selected window (or fewer than 4 observations).
        </div>
        <table v-else class="table is-fullwidth is-striped is-size-7">
          <thead>
            <tr>
              <th>Observed At</th>
              <th>Metric</th>
              <th>Value</th>
              <th>Baseline Mean</th>
              <th>Z-Score</th>
              <th>Method</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(o, idx) in data.outliers" :key="idx">
              <td>{{ formatDate(o.observed_at) }}</td>
              <td>{{ o.metric }}</td>
              <td><strong>{{ o.value }}</strong></td>
              <td>{{ o.baseline_mean }}</td>
              <td>
                <span class="mq-badge mq-badge-danger">{{ o.z_score }}</span>
              </td>
              <td>{{ o.method }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- Price Trend (only when reliable) -->
      <div class="mq-card">
        <h3 class="title is-5 mb-2">Historical Price Trend</h3>
        <p class="is-size-7 has-text-grey mb-3">{{ data.price_history.note }}</p>
        <div v-if="!data.price_history.available" class="mq-empty is-size-7">
          Reliable price history unavailable ({{ data.price_history.reliable_observations_count }} observation(s)).
        </div>
        <div v-else>
          <p class="mb-2 is-size-7">
            <strong>Observed Price Change:</strong>
            {{ data.price_history.price_change_pct > 0 ? '+' : '' }}{{ data.price_history.price_change_pct }}%
          </p>
          <div ref="priceChart" style="height: 260px;"></div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { ref, onMounted, watch, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import Plotly from 'plotly.js-dist-min'
import { useMarketIQStore } from '../../stores/marketiq'
import DemoBanner from '../marketiq/DemoBanner.vue'
import BusinessSelectorBar from '../marketiq/BusinessSelectorBar.vue'

const route = useRoute()
const store = useMarketIQStore()
const data = ref(null)
const loading = ref(true)
const error = ref(null)
const rankChart = ref(null)
const visChart = ref(null)
const priceChart = ref(null)

const filters = ref({ start_date: '', end_date: '', query: '' })

const formatDate = (iso) => (iso ? new Date(iso).toLocaleString() : '—')

const renderCharts = () => {
  if (!data.value?.series?.length) return
  const s = data.value.series
  const x = s.map((p) => p.observed_at.slice(0, 16).replace('T', ' '))

  if (rankChart.value) {
    Plotly.newPlot(
      rankChart.value,
      [
        { x, y: s.map((p) => p.rank_position), name: 'Rank', mode: 'lines+markers', line: { color: '#2563eb' } },
        { x, y: s.map((p) => p.rank_sma3), name: '3-pt SMA', mode: 'lines', line: { color: '#f59e0b', dash: 'dot' } },
        { x, y: s.map((p) => p.rank_sma7), name: '7-pt SMA', mode: 'lines', line: { color: '#10b981', dash: 'dash' } },
      ],
      {
        margin: { t: 20, r: 20, b: 50, l: 45 },
        paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)', font: { color: '#bac7dd' },
        yaxis: { title: 'Rank (1 = Best)', autorange: 'reversed' },
        autosize: true,
      },
      { responsive: true, displayModeBar: false }
    )
  }

  if (visChart.value) {
    Plotly.newPlot(
      visChart.value,
      [
        { x, y: s.map((p) => p.visibility_score), name: 'Visibility', mode: 'lines+markers', line: { color: '#7c3aed' } },
        { x, y: s.map((p) => p.visibility_sma3), name: '3-pt SMA', mode: 'lines', line: { color: '#f59e0b', dash: 'dot' } },
        { x, y: s.map((p) => p.visibility_sma7), name: '7-pt SMA', mode: 'lines', line: { color: '#10b981', dash: 'dash' } },
      ],
      {
        margin: { t: 20, r: 20, b: 50, l: 45 },
        paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)', font: { color: '#bac7dd' },
        yaxis: { title: 'Visibility (0-100)', range: [0, 105] },
        autosize: true,
      },
      { responsive: true, displayModeBar: false }
    )
  }

  if (priceChart.value && data.value.price_history?.available) {
    const obs = data.value.price_history.observations
    Plotly.newPlot(
      priceChart.value,
      [
        {
          x: obs.map((o) => o.observed_at.slice(0, 10)),
          y: obs.map((o) => o.price_amount),
          type: 'scatter',
          mode: 'lines+markers',
          line: { color: '#059669' },
          name: 'Observed Price',
        },
      ],
      {
        margin: { t: 20, r: 20, b: 45, l: 55 },
        paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)', font: { color: '#bac7dd' },
        yaxis: { title: obs[0]?.currency || 'Price' },
        autosize: true,
      },
      { responsive: true, displayModeBar: false }
    )
  }
}

const loadStats = async () => {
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
    const params = {}
    if (filters.value.start_date) params.start_date = filters.value.start_date
    if (filters.value.end_date) params.end_date = filters.value.end_date
    if (filters.value.query) params.query = filters.value.query
    data.value = await store.fetchStatisticalAnalytics(targetId, params)
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  } finally {
    loading.value = false
    await nextTick()
    renderCharts()
  }
}

const clearFilters = () => {
  filters.value = { start_date: '', end_date: '', query: '' }
  loadStats()
}

watch(() => route.params.id, loadStats)
onMounted(loadStats)
</script>
