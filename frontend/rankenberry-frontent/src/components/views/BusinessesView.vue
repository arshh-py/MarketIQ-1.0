<template>
  <div>
    <DemoBanner :isDemo="store.isSerpDemo" />
    <div class="columns is-vcentered mb-4">
      <div class="column">
        <h1 class="title is-3 mb-1">Brands &amp; Market Candidates</h1>
        <p class="subtitle is-6 has-text-grey">
          Compare observed search presence and open a profile for source-backed analysis. Solar manufacturer matches require source verification.
        </p>
      </div>
      <div class="column is-narrow">
        <router-link to="/discover" class="button is-primary">+ New Discovery Run</router-link>
      </div>
    </div>

    <div class="mq-card mb-4">
      <div class="columns is-multiline">
        <div class="column is-4">
          <input v-model="search" @input="applyFilters" class="input" type="text" placeholder="Search name, domain, category..." />
        </div>
        <div class="column is-3">
          <div class="select is-fullwidth">
            <select v-model="industryFilter" @change="applyFilters">
              <option value="">All Industries</option>
              <option v-for="i in store.industries" :key="i.id" :value="i.id">{{ i.name }}</option>
            </select>
          </div>
        </div>
        <div class="column is-3">
          <div class="select is-fullwidth">
            <select v-model="locationFilter" @change="applyFilters">
              <option value="">All Locations</option>
              <option v-for="l in store.locations" :key="l.id" :value="l.id">{{ l.name }}</option>
            </select>
          </div>
        </div>
        <div class="column is-2">
          <button @click="resetFilters" class="button is-light is-fullwidth">Reset</button>
        </div>
      </div>
    </div>

    <div v-if="loading" class="notification is-info is-light">Loading discovered businesses...</div>
    <div v-else-if="store.businesses.length === 0" class="mq-empty">
      <p class="mb-3">No businesses match your current filters.</p>
      <router-link to="/discover" class="button is-primary is-small">Run Business Discovery</router-link>
    </div>

    <div v-else class="mq-card">
      <div class="table-container">
        <table class="table is-fullwidth is-hoverable is-striped is-size-7">
          <thead>
            <tr>
              <th>Business</th>
              <th>Industry</th>
              <th>Location</th>
              <th>Latest Rank</th>
              <th>Visibility</th>
              <th>Comparable Price</th>
              <th>Rating</th>
              <th>Provenance</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="b in store.businesses" :key="b.id">
              <td>
                <router-link :to="`/businesses/${b.id}`" class="has-text-weight-bold is-size-6">
                  {{ b.name }}
                </router-link>
                <div v-if="b.website_url" class="has-text-grey">
                  <a :href="b.website_url" target="_blank" rel="noopener noreferrer">{{ b.domain || b.website_url }}</a>
                </div>
              </td>
              <td>{{ b.industry_name }}</td>
              <td>{{ b.location_name }}</td>
              <td>{{ b.latest_rank ? `#${b.latest_rank}` : 'Not ranked' }}</td>
              <td>{{ b.latest_visibility !== null ? `${b.latest_visibility}/100` : '—' }}</td>
              <td>{{ b.average_price !== null ? `${b.price_currency} ${b.average_price}` : '—' }}</td>
              <td>{{ b.latest_rating !== null ? `${b.latest_rating}/5 (${b.latest_review_count || '?'})` : '—' }}</td>
              <td>
                <span class="mq-badge" :class="b.is_demo ? 'mq-badge-demo' : 'mq-badge-live'">
                  {{ b.is_demo ? 'DEMO' : (b.is_manual ? 'MANUAL' : 'LIVE') }}
                </span>
                <div class="has-text-grey mt-1">{{ formatDate(b.last_collected_at) }}</div>
              </td>
              <td>
                <div class="buttons are-small">
                  <router-link :to="`/businesses/${b.id}`" class="button is-link is-light">Profile</router-link>
                  <router-link :to="`/businesses/${b.id}/ai`" class="button is-primary is-light">AI</router-link>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useMarketIQStore } from '../../stores/marketiq'
import DemoBanner from '../marketiq/DemoBanner.vue'

const store = useMarketIQStore()
const loading = ref(true)
const search = ref('')
const industryFilter = ref('')
const locationFilter = ref('')

const formatDate = (iso) => (iso ? new Date(iso).toLocaleDateString() : '—')

const applyFilters = async () => {
  loading.value = true
  try {
    await store.fetchBusinesses({
      search: search.value || undefined,
      industry_id: industryFilter.value || undefined,
      location_id: locationFilter.value || undefined,
    })
  } finally {
    loading.value = false
  }
}

const resetFilters = () => {
  search.value = ''
  industryFilter.value = ''
  locationFilter.value = ''
  applyFilters()
}

onMounted(async () => {
  await Promise.all([store.fetchSettings(), store.fetchReferenceData(), applyFilters()])
})
</script>
