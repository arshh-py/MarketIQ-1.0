<template>
  <div>
    <DemoBanner :isDemo="data?.business?.is_demo || store.isSerpDemo" />
    <BusinessSelectorBar :business="store.selectedBusiness" :businesses="store.businesses" layerRoute="basic" />

    <div v-if="loading" class="notification is-info is-light">Loading Layer 1 Basic Analytics...</div>
    <div v-else-if="error" class="notification is-danger is-light">{{ error }}</div>

    <template v-else-if="data">
      <div class="mq-kpi-grid mb-4">
        <div class="mq-kpi-card">
          <div class="mq-kpi-label">Best SERP Rank</div>
          <div class="mq-kpi-value">{{ data.metrics.best_rank !== null ? `#${data.metrics.best_rank}` : 'N/A' }}</div>
          <div class="mq-kpi-sub">Avg rank: {{ data.metrics.average_rank ?? 'N/A' }}</div>
        </div>
        <div class="mq-kpi-card">
          <div class="mq-kpi-label">Search Visibility</div>
          <div class="mq-kpi-value">{{ data.metrics.average_visibility !== null ? `${data.metrics.average_visibility}/100` : 'N/A' }}</div>
          <div class="mq-kpi-sub">Top-10 rate: {{ data.metrics.top_10_rate_pct !== null ? `${data.metrics.top_10_rate_pct}%` : 'N/A' }}</div>
        </div>
        <div class="mq-kpi-card">
          <div class="mq-kpi-label">Average Price</div>
          <div class="mq-kpi-value">
            {{ data.metrics.average_price !== null ? `${data.metrics.currency} ${data.metrics.average_price}` : 'Not Observed' }}
          </div>
          <div class="mq-kpi-sub">
            Market avg: {{ data.metrics.market_average_price !== null ? `${data.metrics.currency} ${data.metrics.market_average_price}` : 'N/A' }}
          </div>
        </div>
        <div class="mq-kpi-card">
          <div class="mq-kpi-label">Price Difference vs Market</div>
          <div class="mq-kpi-value">
            {{ data.metrics.percentage_difference_vs_market !== null ? `${data.metrics.percentage_difference_vs_market > 0 ? '+' : ''}${data.metrics.percentage_difference_vs_market}%` : 'N/A' }}
          </div>
          <div class="mq-kpi-sub">
            Absolute diff: {{ data.metrics.price_difference_vs_market !== null ? `${data.metrics.currency} ${data.metrics.price_difference_vs_market}` : 'N/A' }}
          </div>
        </div>
        <div class="mq-kpi-card">
          <div class="mq-kpi-label">Reviews &amp; Rating</div>
          <div class="mq-kpi-value">{{ data.metrics.latest_rating !== null ? `${data.metrics.latest_rating}/5` : 'Not Observed' }}</div>
          <div class="mq-kpi-sub">{{ data.metrics.latest_review_count !== null ? `${data.metrics.latest_review_count} reviews` : 'No count available' }}</div>
        </div>
      </div>

      <div v-if="data.data_gaps?.length" class="notification is-warning is-light is-size-7 mb-4">
        <strong>Transparency &amp; Missing Data Notice:</strong>
        <ul class="mt-1 ml-4" style="list-style: disc;">
          <li v-for="(g, i) in data.data_gaps" :key="i">{{ g }}</li>
        </ul>
      </div>

      <div class="columns is-multiline">
        <!-- SERP Rankings -->
        <div class="column is-6">
          <div class="mq-card">
            <h3 class="title is-5 mb-3">Latest SERP Rankings</h3>
            <div v-if="!data.serp_rankings.length" class="mq-empty">No SERP snapshots recorded.</div>
            <table v-else class="table is-fullwidth is-striped is-size-7">
              <thead>
                <tr>
                  <th>Query</th>
                  <th>Rank</th>
                  <th>Visibility</th>
                  <th>Observed</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="r in data.serp_rankings" :key="r.id">
                  <td>{{ r.query }}</td>
                  <td><strong>{{ r.rank_position ? `#${r.rank_position}` : (r.visibility_score === null ? 'Data unavailable' : 'Not found') }}</strong></td>
                  <td>{{ r.visibility_score !== null ? `${r.visibility_score}/100` : 'Data unavailable' }}</td>
                  <td><a v-if="r.url" :href="r.url" target="_blank" rel="noopener noreferrer">{{ formatDate(r.observed_at) }} ↗</a><span v-else>{{ formatDate(r.observed_at) }}</span></td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <!-- Publicly Available Prices -->
        <div class="column is-6">
          <div class="mq-card">
            <h3 class="title is-5 mb-3">Publicly Observed Prices</h3>
            <div v-if="!data.prices.length" class="mq-empty">
              No public prices observed. MarketIQ never fabricates pricing values.
            </div>
            <table v-else class="table is-fullwidth is-striped is-size-7">
              <thead>
                <tr>
                  <th>Item / Offering</th>
                  <th>Price</th>
                  <th>Source</th>
                  <th>Observed</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="p in data.prices" :key="p.id">
                  <td>{{ p.item_name }}</td>
                  <td><strong>{{ p.currency }} {{ p.price_amount }}</strong></td>
                  <td><a v-if="p.source_url" :href="p.source_url" target="_blank" rel="noopener noreferrer">{{ p.source_name }} ↗</a><span v-else>{{ p.source_name }}</span></td>
                  <td>{{ formatDate(p.observed_at) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <!-- Competitor Comparison -->
        <div class="column is-12">
          <div class="mq-card">
            <h3 class="title is-5 mb-3">Peer &amp; Competitor Comparison ({{ data.business.industry_name }} · {{ data.business.location_name }})</h3>
            <p v-if="data.comparison_query" class="is-size-7 has-text-grey mb-3">Latest observations for the same query: {{ data.comparison_query }}. A dash means that peer has no observation for this query.</p>
            <div v-if="!data.competitor_comparison.length" class="mq-empty">
              No peer businesses in this industry and location yet.
            </div>
            <template v-else>
              <div ref="compChart" style="height: 280px;" class="mb-4"></div>
              <div class="table-container">
                <table class="table is-fullwidth is-hoverable is-size-7">
                  <thead>
                    <tr>
                      <th>Competitor</th>
                      <th>{{ data.comparison_query ? 'Query rank' : 'Avg rank' }}</th>
                      <th>{{ data.comparison_query ? 'Query visibility' : 'Avg visibility' }}</th>
                      <th>Avg Price</th>
                      <th>Target vs Peer Price %</th>
                      <th>Rating</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="c in data.competitor_comparison" :key="c.business_id">
                      <td>
                        <router-link :to="`/businesses/${c.business_id}/basic`" class="has-text-weight-semibold">
                          {{ c.name }}
                        </router-link>
                      </td>
                      <td>{{ c.average_rank !== null ? `#${c.average_rank}` : '—' }}</td>
                      <td>{{ c.average_visibility !== null ? `${c.average_visibility}/100` : '—' }}</td>
                      <td>{{ c.average_price !== null ? `${c.currency} ${c.average_price}` : 'Not observed' }}</td>
                      <td>
                        {{ c.price_pct_diff_from_target !== null ? `${c.price_pct_diff_from_target > 0 ? '+' : ''}${c.price_pct_diff_from_target}%` : '—' }}
                      </td>
                      <td>{{ c.rating !== null ? `${c.rating}/5` : '—' }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </template>
          </div>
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
const compChart = ref(null)

const formatDate = (iso) => (iso ? new Date(iso).toLocaleDateString() : '—')

const renderChart = () => {
  if (!compChart.value || !data.value?.competitor_comparison?.length) return
  const peers = data.value.competitor_comparison.slice(0, 6)
  const names = [data.value.business.name, ...peers.map((p) => p.name)]
  const vis = [data.value.comparison_target_visibility ?? null, ...peers.map((p) => p.average_visibility ?? null)]
  Plotly.newPlot(
    compChart.value,
    [
      {
        x: names,
        y: vis,
        type: 'bar',
        marker: { color: ['#2563eb', ...peers.map(() => '#94a3b8')] },
      },
    ],
    {
      title: 'Search Visibility Comparison (0-100)',
      paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)', font: { color: '#bac7dd' },
      margin: { t: 40, r: 20, b: 60, l: 45 },
      yaxis: { range: [0, 105] },
      autosize: true,
    },
    { responsive: true, displayModeBar: false }
  )
}

const load = async () => {
  loading.value = true
  error.value = null
  try {
    await Promise.all([store.fetchSettings(), store.fetchBusinesses()])
    const targetId = route.params.id || store.businesses[0]?.id
    if (!targetId) {
      error.value = 'No businesses available yet. Discover or add a business first.'
      return
    }
    await store.fetchBusinessProfile(targetId)
    data.value = await store.fetchBasicAnalytics(targetId)
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  } finally {
    loading.value = false
    await nextTick()
    renderChart()
  }
}

watch(() => route.params.id, load)
onMounted(load)
</script>
