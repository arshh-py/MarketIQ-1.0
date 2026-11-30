<template>
  <div>
    <DemoBanner :isDemo="store.isSerpDemo" />
    <h1 class="title is-3 mb-1">Industry &amp; Location Discovery</h1>
    <p class="subtitle is-6 has-text-grey mb-4">
      Generate multi-query SERP discovery runs across any industry and city, extract business entities, and deduplicate automatically.
    </p>

    <div class="columns is-multiline">
      <!-- Automated SERP Discovery -->
      <div class="column is-7">
        <div class="mq-card">
          <h3 class="title is-5 mb-3">SERP Business Discovery Engine</h3>
          <form @submit.prevent="runDiscovery">
            <div class="columns">
              <div class="column">
                <div class="field">
                  <label class="label">Industry (Preset or Custom)</label>
                  <div class="control">
                    <input
                      v-model="form.industry"
                      list="industry-options"
                      class="input"
                      placeholder="e.g., restaurants, hotels, education, logistics"
                      required
                    />
                    <datalist id="industry-options">
                      <option v-for="ind in store.industries" :key="ind.id" :value="ind.name" />
                    </datalist>
                  </div>
                </div>
              </div>
              <div class="column">
                <div class="field">
                  <label class="label">Location / City</label>
                  <div class="control">
                    <input
                      v-model="form.location"
                      list="location-options"
                      class="input"
                      placeholder="e.g., Jaipur, India"
                      required
                    />
                    <datalist id="location-options">
                      <option v-for="loc in store.locations" :key="loc.id" :value="loc.name" />
                    </datalist>
                  </div>
                </div>
              </div>
            </div>

            <div class="columns">
              <div class="column is-8">
                <div class="field">
                  <label class="label">Optional Search Terms</label>
                  <div class="control">
                    <input
                      v-model="form.search_terms"
                      class="input"
                      type="text"
                      placeholder="e.g., boutique rooftop, NEET coaching, dental implant"
                    />
                  </div>
                </div>
              </div>
              <div class="column is-4">
                <div class="field">
                  <label class="label">Queries per Run</label>
                  <div class="control">
                    <div class="select is-fullwidth">
                      <select v-model.number="form.max_queries">
                        <option :value="1">1 Query</option>
                        <option :value="2">2 Queries</option>
                        <option :value="3">3 Queries</option>
                        <option :value="4">4 Queries</option>
                      </select>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <div class="field">
              <button type="submit" class="button is-primary" :class="{ 'is-loading': store.loading }">
                Run Business Discovery
              </button>
            </div>
          </form>

          <div v-if="error" class="notification is-danger is-light mt-3">{{ error }}</div>

          <div v-if="result" class="mt-4">
            <div class="notification is-light" :class="result.is_demo ? 'is-warning' : 'is-success'">
              <strong>{{ result.is_demo ? 'DEMO MODE DISCOVERY COMPLETE' : 'LIVE SERP DISCOVERY COMPLETE' }}:</strong>
              Found {{ result.businesses.length }} businesses ({{ result.new_businesses_created }} created,
              {{ result.deduplicated_matches }} deduplicated) across {{ result.queries_executed.length }} queries.
              <div class="mt-2 is-size-7">
                <strong>Queries executed:</strong> {{ result.queries_executed.join(' | ') }}
              </div>
            </div>

            <div class="table-container">
              <table class="table is-fullwidth is-striped is-hoverable is-size-7">
                <thead>
                  <tr>
                    <th>Business Name</th>
                    <th>Website</th>
                    <th>Rank</th>
                    <th>Avg Price</th>
                    <th>Rating</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="b in result.businesses" :key="b.id">
                    <td><strong>{{ b.name }}</strong></td>
                    <td>
                      <a v-if="b.website_url" :href="b.website_url" target="_blank" rel="noopener noreferrer">{{ b.domain || b.website_url }}</a>
                      <span v-else>—</span>
                    </td>
                    <td>{{ b.latest_rank ? `#${b.latest_rank}` : '—' }}</td>
                    <td>{{ b.average_price !== null ? `${b.price_currency} ${b.average_price}` : 'Not observed' }}</td>
                    <td>{{ b.latest_rating !== null ? `${b.latest_rating}/5` : 'Not observed' }}</td>
                    <td>
                      <router-link :to="`/businesses/${b.id}`" class="button is-small is-link is-light">
                        Open Profile
                      </router-link>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>

      <!-- Manual Business Addition -->
      <div class="column is-5">
        <div class="mq-card">
          <h3 class="title is-5 mb-3">Manually Add a Business</h3>
          <form @submit.prevent="addManual">
            <div class="field">
              <label class="label is-small">Business Name *</label>
              <input v-model="manual.name" class="input is-small" required placeholder="e.g., Pink City Heritage Bistro" />
            </div>
            <div class="columns is-mobile">
              <div class="column">
                <label class="label is-small">Industry *</label>
                <input v-model="manual.industry" list="industry-options" class="input is-small" required placeholder="Restaurants" />
              </div>
              <div class="column">
                <label class="label is-small">Location *</label>
                <input v-model="manual.location" list="location-options" class="input is-small" required placeholder="Jaipur, India" />
              </div>
            </div>
            <div class="field">
              <label class="label is-small">Website URL</label>
              <input v-model="manual.website_url" class="input is-small" type="url" placeholder="https://example.com" />
            </div>
            <div class="field">
              <label class="label is-small">Services (comma separated)</label>
              <input v-model="manualServicesText" class="input is-small" placeholder="Dine-in, Catering, Delivery" />
            </div>
            <div class="columns is-mobile">
              <div class="column">
                <label class="label is-small">Observed Price</label>
                <input v-model.number="manual.initial_price_amount" class="input is-small" type="number" step="0.01" placeholder="1200" />
              </div>
              <div class="column">
                <label class="label is-small">Currency</label>
                <input v-model="manual.initial_price_currency" class="input is-small" placeholder="INR" />
              </div>
              <div class="column">
                <label class="label is-small">Rating (0-5)</label>
                <input v-model.number="manual.initial_rating" class="input is-small" type="number" step="0.1" min="0" max="5" placeholder="4.5" />
              </div>
            </div>
            <div class="field">
              <label class="label is-small">Description</label>
              <textarea v-model="manual.description" class="textarea is-small" rows="2" placeholder="Short verified business summary"></textarea>
            </div>
            <button type="submit" class="button is-dark is-fullwidth is-small" :class="{ 'is-loading': savingManual }">
              Save Business Profile
            </button>
          </form>
          <p v-if="manualMsg" class="notification is-success is-light mt-3 is-size-7">{{ manualMsg }}</p>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useMarketIQStore } from '../../stores/marketiq'
import DemoBanner from '../marketiq/DemoBanner.vue'

const store = useMarketIQStore()
const error = ref(null)
const result = ref(null)
const savingManual = ref(false)
const manualMsg = ref('')

const form = ref({
  industry: 'Restaurants & Dining',
  location: 'Jaipur, India',
  search_terms: '',
  max_queries: 3,
})

const manual = ref({
  name: '',
  industry: 'Restaurants & Dining',
  location: 'Jaipur, India',
  website_url: '',
  description: '',
  initial_price_amount: null,
  initial_price_currency: 'INR',
  initial_rating: null,
})
const manualServicesText = ref('')

const runDiscovery = async () => {
  error.value = null
  try {
    result.value = await store.discoverBusinesses(form.value)
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  }
}

const addManual = async () => {
  savingManual.value = true
  manualMsg.value = ''
  error.value = null
  try {
    const payload = {
      ...manual.value,
      website_url: manual.value.website_url || null,
      description: manual.value.description || null,
      initial_price_amount: manual.value.initial_price_amount || null,
      initial_rating: manual.value.initial_rating || null,
      services: manualServicesText.value
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean),
    }
    const res = await store.addManualBusiness(payload)
    manualMsg.value = res.deduplicated
      ? `Matched existing business '${res.business.name}' (deduplicated).`
      : `Created business '${res.business.name}' (ID ${res.business.id}).`
    manual.value.name = ''
    manual.value.website_url = ''
    manual.value.description = ''
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  } finally {
    savingManual.value = false
  }
}

onMounted(async () => {
  await Promise.all([store.fetchSettings(), store.fetchReferenceData()])
})
</script>
