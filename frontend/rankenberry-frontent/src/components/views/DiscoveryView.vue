<template>
  <div>
    <DemoBanner :isDemo="store.isSerpDemo" />
    <h1 class="title is-3 mb-1">Discover Brands &amp; Manufacturers</h1>
    <p class="subtitle is-6 has-text-grey mb-4">
      Search live public results across industries and locations. Results are candidates; check their sources before relying on a match.
    </p>

    <div class="mq-industry-picks mb-5" aria-label="Choose an industry">
      <button v-for="industry in industryPicks" :key="industry.name" type="button" class="mq-industry-pick" :class="{ selected: form.industry === industry.name }" @click="form.industry = industry.name">
        <span aria-hidden="true">{{ industry.icon }}</span><span>{{ industry.name }}</span>
      </button>
    </div>

    <div class="columns is-multiline">
      <!-- Automated SERP Discovery -->
      <div class="column is-7">
        <div class="mq-card">
          <h3 class="title is-5 mb-3">Explore the market</h3>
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
                      placeholder="e.g., brand name, product or service"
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
                        <option :value="5">5 Queries</option>
                      </select>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <div class="field">
              <button type="submit" class="button is-primary" :class="{ 'is-loading': store.loading }">
                Search live market
              </button>
              <p class="help has-text-grey">Each query uses an API request. Local searches use your city; solar brand searches use the selected country.</p>
            </div>
          </form>

          <div v-if="error" class="notification is-danger is-light mt-3">{{ error }}</div>

          <div v-if="result" class="mt-4">
            <div v-if="result.errors?.length" class="notification is-warning is-light">{{ result.collection_job_ids?.length ? 'Some queries failed' : 'Search failed' }}: {{ result.errors.join(' | ') }}</div>
            <div class="notification is-light" :class="result.errors?.length && !result.collection_job_ids?.length ? 'is-danger' : (result.is_demo ? 'is-warning' : 'is-success')">
              <strong>{{ result.errors?.length && !result.collection_job_ids?.length ? 'SEARCH DID NOT COMPLETE' : (result.is_demo ? 'DEMO MODE DISCOVERY COMPLETE' : 'LIVE SERP DISCOVERY COMPLETE') }}:</strong>
              Found {{ result.businesses.length }} candidates ({{ result.new_businesses_created }} created,
              {{ result.deduplicated_matches }} deduplicated) across {{ result.queries_executed.length }} queries.
              <div class="mt-2 is-size-7">
                <strong>Queries executed:</strong> {{ result.queries_executed.join(' | ') }}
              </div>
              <p class="mt-2 is-size-7">Candidates are inferred from search results. Check their source websites; ranking is for the recorded query.</p>
            </div>
            <div class="is-flex is-align-items-center mb-3" style="gap: .75rem; flex-wrap: wrap">
              <button class="button is-small is-link is-light" :disabled="scheduling" @click="scheduleDiscovery">{{ scheduling ? 'Scheduling…' : 'Repeat this market every 5 hours' }}</button>
              <span class="is-size-7 has-text-grey">{{ scheduleMessage }}</span>
            </div>
            <div v-if="!result.businesses.length" class="mq-empty mb-3">{{ result.errors?.length && !result.collection_job_ids?.length ? 'No live queries succeeded. Check the error above and retry.' : 'No matching candidates found in the returned results. Try a broader keyword or another location.' }}</div>

            <div class="table-container">
              <table class="table is-fullwidth is-striped is-hoverable is-size-7">
                <thead>
                  <tr>
                    <th>Brand candidate</th>
                    <th>Website</th>
                    <th>Rank</th>
                    <th>Price</th>
                    <th>Rating</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="b in result.businesses" :key="b.id">
                    <td><strong>{{ b.name }}</strong></td>
                    <td>
                      <a v-if="b.website_url" :href="b.website_url" target="_blank" rel="noopener noreferrer">{{ b.domain || b.website_url }}</a>
                      <a v-else-if="b.latest_query" :href="`https://www.google.com/search?q=${encodeURIComponent(b.latest_query)}`" target="_blank" rel="noopener noreferrer">Search source ↗</a>
                      <span v-else>Data unavailable</span>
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
        <details class="mq-card mq-manual-entry">
          <summary class="title is-5 mb-3">Add a brand manually</summary>
          <p class="is-size-7 has-text-grey mb-3">Use this when a brand is missing from search. Manual entries are identified separately.</p>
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
        </details>
      </div>
    </div>
    <ProductPlacesMap :initial-product="form.search_terms" :initial-location="form.location" />
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useMarketIQStore } from '../../stores/marketiq'
import DemoBanner from '../marketiq/DemoBanner.vue'
import ProductPlacesMap from '../marketiq/ProductPlacesMap.vue'

const store = useMarketIQStore()
const industryPicks = [
  { name: 'Solar Energy', icon: '☀' }, { name: 'Restaurants & Dining', icon: '🍽' },
  { name: 'Healthcare & Clinics', icon: '✚' }, { name: 'Education & Coaching', icon: '✦' },
  { name: 'Hotels & Hospitality', icon: '⌂' }, { name: 'Real Estate', icon: '▦' },
  { name: 'Retail & E-Commerce', icon: '◇' }, { name: 'Automobile', icon: '◉' },
]
const error = ref(null)
const result = ref(null)
const savingManual = ref(false)
const manualMsg = ref('')
const scheduling = ref(false)
const scheduleMessage = ref('')
const lastSearchForm = ref(null)

const form = ref({
  industry: 'Solar Energy',
  location: 'Jaipur, India',
  search_terms: '',
  max_queries: 5,
})

const manual = ref({
  name: '',
  industry: 'Solar Energy',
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
  result.value = null
  scheduleMessage.value = ''
  try {
    const submitted = { ...form.value }
    result.value = await store.discoverBusinesses(submitted)
    lastSearchForm.value = submitted
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  }
}

const scheduleDiscovery = async () => {
  scheduling.value = true
  scheduleMessage.value = ''
  try {
    const selected = lastSearchForm.value
    if (!selected) throw new Error('Run a search first.')
    const existing = await store.fetchSchedules()
    const match = existing.find(s => s.active && s.industry_name?.toLowerCase() === selected.industry.trim().toLowerCase() && s.location_name?.toLowerCase() === selected.location.trim().toLowerCase() && (s.search_terms || '').trim().toLowerCase() === (selected.search_terms || '').trim().toLowerCase() && s.frequency === 'five_hours')
    if (match) {
      scheduleMessage.value = `Already scheduled; next run ${new Date(match.next_run).toLocaleString()}.`
    } else {
      const schedule = await store.createSchedule({ industry: selected.industry, location: selected.location, search_terms: selected.search_terms || null, frequency: 'five_hours' })
      scheduleMessage.value = `Scheduled; next run ${new Date(schedule.next_run).toLocaleString()}. Backend must remain online.`
    }
  } catch (err) {
    scheduleMessage.value = `Schedule failed: ${err.response?.data?.detail || err.message}`
  } finally { scheduling.value = false }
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
