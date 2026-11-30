<template>
  <div>
    <DemoBanner :isDemo="business?.is_demo || store.isSerpDemo" />
    <BusinessSelectorBar :business="business" :businesses="store.businesses" />

    <div v-if="loading" class="notification is-info is-light">Loading business profile...</div>
    <div v-else-if="error" class="notification is-danger is-light">{{ error }}</div>

    <template v-else-if="business">
      <div class="columns is-multiline">
        <!-- Overview -->
        <div class="column is-7">
          <div class="mq-card mb-4">
            <div class="is-flex is-justify-content-space-between is-align-items-center mb-3">
              <h3 class="title is-5 mb-0">Business Overview</h3>
              <button @click="refreshSnapshot" class="button is-small is-primary" :class="{ 'is-loading': refreshing }">
                Collect New SERP Snapshot
              </button>
            </div>
            <p class="mb-3">{{ business.description || 'No description captured yet.' }}</p>
            <p v-if="business.category === 'Solar manufacturer candidate'" class="is-size-7 has-text-grey mb-3">Manufacturer candidate inferred from search results. Verify the original source before making purchasing decisions.</p>
            <a v-if="business.website_url" :href="business.website_url" target="_blank" rel="noopener noreferrer" class="is-size-7">Open source website ↗</a>
            <div class="columns is-multiline is-size-7">
              <div class="column is-6"><strong>Category:</strong> {{ business.category || '—' }}</div>
              <div class="column is-6"><strong>Industry:</strong> {{ business.industry_name }}</div>
              <div class="column is-6"><strong>Location:</strong> {{ business.location_name }}</div>
              <div class="column is-6"><strong>First Seen:</strong> {{ formatDate(business.first_seen_at) }}</div>
              <div class="column is-6"><strong>Data Source:</strong> {{ business.data_source_name || 'SERP' }}</div>
              <div class="column is-6"><strong>Last Collected:</strong> {{ formatDate(business.last_collected_at) }}</div>
            </div>

            <div class="mt-3" v-if="business.services?.length">
              <strong class="is-size-7">Observed Services:</strong>
              <div class="tags mt-1">
                <span v-for="s in business.services" :key="s" class="tag is-info is-light">{{ s }}</span>
              </div>
            </div>
            <div class="mt-2" v-if="business.products?.length">
              <strong class="is-size-7">Observed Products / Packages:</strong>
              <div class="tags mt-1">
                <span v-for="p in business.products" :key="p" class="tag is-link is-light">{{ p }}</span>
              </div>
            </div>
          </div>

          <!-- Quick Navigation Cards to 4 Layers -->
          <div class="columns is-multiline">
            <div class="column is-6">
              <router-link :to="`/businesses/${business.id}/basic`" class="mq-card is-block" style="text-decoration: none; color: inherit;">
                <span class="mq-badge mq-badge-info mb-2">Layer 1</span>
                <h4 class="title is-6 mb-1">Basic Business Analytics</h4>
                <p class="is-size-7 has-text-grey">Rankings, visibility score, average prices, reviews, and peer comparison.</p>
              </router-link>
            </div>
            <div class="column is-6">
              <router-link :to="`/businesses/${business.id}/statistical`" class="mq-card is-block" style="text-decoration: none; color: inherit;">
                <span class="mq-badge mq-badge-info mb-2">Layer 2</span>
                <h4 class="title is-6 mb-1">Statistical Analytics</h4>
                <p class="is-size-7 has-text-grey">Historical SERP trends, moving averages, growth %, and outlier detection.</p>
              </router-link>
            </div>
            <div class="column is-6">
              <router-link :to="`/businesses/${business.id}/ai`" class="mq-card is-block" style="text-decoration: none; color: inherit;">
                <span class="mq-badge mq-badge-purple mb-2">Layer 3</span>
                <h4 class="title is-6 mb-1">AI Business Intelligence</h4>
                <p class="is-size-7 has-text-grey">Facts vs statistical findings vs AI interpretations vs uncertain predictions.</p>
              </router-link>
            </div>
            <div class="column is-6">
              <router-link :to="`/businesses/${business.id}/research`" class="mq-card is-block" style="text-decoration: none; color: inherit;">
                <span class="mq-badge mq-badge-live mb-2">Layer 4</span>
                <h4 class="title is-6 mb-1">Research-Backed Intelligence</h4>
                <p class="is-size-7 has-text-grey">OpenAlex &amp; Semantic Scholar papers compared against MarketIQ observations.</p>
              </router-link>
            </div>
          </div>
        </div>

        <!-- Right column: Competitors + Manual Price/Review Observation -->
        <div class="column is-5">
          <div class="mq-card mb-4">
            <h3 class="title is-5 mb-3">Discovered Competitors</h3>
            <div v-if="!business.competitors?.length" class="mq-empty is-size-7">
              No co-occurring SERP competitors linked yet.
            </div>
            <div v-else>
              <div v-for="c in business.competitors" :key="c.id" class="is-flex is-justify-content-space-between is-align-items-center py-2" style="border-bottom: 1px solid #f1f5f9;">
                <div>
                  <router-link :to="`/businesses/${c.id}`" class="has-text-weight-semibold is-size-7">
                    {{ c.name }}
                  </router-link>
                  <div class="is-size-7 has-text-grey">{{ c.domain || 'No domain' }}</div>
                </div>
                <span class="mq-badge mq-badge-info">Overlap {{ c.overlap_score }}</span>
              </div>
            </div>
          </div>

          <div class="mq-card">
            <h3 class="title is-6 mb-2">Record Verified Price Observation</h3>
            <form @submit.prevent="submitPrice" class="mb-4">
              <div class="field is-grouped">
                <input v-model="priceForm.item_name" class="input is-small mr-2" placeholder="Item / Service" required />
                <input v-model.number="priceForm.price_amount" class="input is-small mr-2" type="number" step="0.01" placeholder="Amount" required style="max-width: 110px;" />
                <input v-model="priceForm.currency" class="input is-small" placeholder="INR" style="max-width: 70px;" />
              </div>
              <button type="submit" class="button is-small is-dark">Add Price Observation</button>
            </form>

            <h3 class="title is-6 mb-2">Record Verified Review Observation</h3>
            <form @submit.prevent="submitReview">
              <div class="field is-grouped">
                <input v-model.number="reviewForm.rating" class="input is-small mr-2" type="number" step="0.1" min="0" max="5" placeholder="Rating (0-5)" required />
                <input v-model.number="reviewForm.review_count" class="input is-small" type="number" min="0" placeholder="Review count" />
              </div>
              <button type="submit" class="button is-small is-dark">Add Review Observation</button>
            </form>
            <p v-if="actionMsg" class="notification is-success is-light mt-3 is-size-7">{{ actionMsg }}</p>
          </div>
        </div>
      </div>
    </template>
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
const business = ref(null)
const loading = ref(true)
const error = ref(null)
const refreshing = ref(false)
const actionMsg = ref('')

const priceForm = ref({ item_name: '', price_amount: null, currency: 'INR' })
const reviewForm = ref({ rating: null, review_count: null })

const formatDate = (iso) => (iso ? new Date(iso).toLocaleString() : '—')

const load = async () => {
  loading.value = true
  error.value = null
  try {
    await Promise.all([store.fetchSettings(), store.fetchBusinesses()])
    business.value = await store.fetchBusinessProfile(route.params.id)
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  } finally {
    loading.value = false
  }
}

const refreshSnapshot = async () => {
  refreshing.value = true
  actionMsg.value = ''
  try {
    const snap = await store.collectBusinessSnapshot(business.value.id)
    business.value = await store.fetchBusinessProfile(business.value.id)
    actionMsg.value = `Query: ${snap.query}. ${snap.rank_position ? 'Rank #' + snap.rank_position : 'Not found in returned results'} · Visibility ${snap.visibility_score}/100.`
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  } finally {
    refreshing.value = false
  }
}

const submitPrice = async () => {
  await store.addPriceObservation(business.value.id, priceForm.value)
  priceForm.value = { item_name: '', price_amount: null, currency: 'INR' }
  business.value = await store.fetchBusinessProfile(business.value.id)
  actionMsg.value = 'Manual price observation saved.'
}

const submitReview = async () => {
  await store.addReviewObservation(business.value.id, reviewForm.value)
  reviewForm.value = { rating: null, review_count: null }
  business.value = await store.fetchBusinessProfile(business.value.id)
  actionMsg.value = 'Manual review observation saved.'
}

watch(() => route.params.id, load)
onMounted(load)
</script>
