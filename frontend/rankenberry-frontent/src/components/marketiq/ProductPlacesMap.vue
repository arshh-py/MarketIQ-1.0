<template>
  <section class="mq-card product-places mt-5" aria-labelledby="places-title">
    <div class="places-heading">
      <div>
        <span class="mq-badge mq-badge-info">LIVE MAP SEARCH</span>
        <h2 id="places-title" class="title is-5 mt-2 mb-1">Find places for a product</h2>
        <p class="is-size-7 has-text-grey">Explore relevant map listings and potential customer types in a location.</p>
      </div>
    </div>
    <form class="columns is-multiline mt-2" @submit.prevent="search">
      <div class="column is-4"><label class="label is-small" for="places-product">Product</label><input id="places-product" v-model.trim="product" class="input is-small" required maxlength="120" placeholder="e.g. solar panels" /></div>
      <div class="column is-3"><label class="label is-small" for="places-location">City / location</label><input id="places-location" v-model.trim="location" class="input is-small" required maxlength="120" placeholder="e.g. Jaipur, India" /></div>
      <div class="column is-3"><label class="label is-small" for="places-type">Place type (optional)</label><input id="places-type" v-model.trim="placeType" class="input is-small" maxlength="120" placeholder="e.g. hotels, farms" /></div>
      <div class="column is-2"><label class="label is-small" for="places-country">Country code</label><input id="places-country" v-model.trim="country" class="input is-small" required minlength="2" maxlength="2" pattern="[A-Za-z]{2}" placeholder="IN" /></div>
      <div class="column is-12 pt-0 buttons"><button class="button is-primary is-small" type="submit" :disabled="loading" :class="{ 'is-loading': loading }">Search places on map</button><button v-if="showDiscoveryInputs" class="button is-small is-light" type="button" @click="useDiscoveryInputs">Use discovery inputs</button></div>
    </form>
    <p class="is-size-7 places-note">A listing is a potential lead, not evidence that it needs or sells the product. Verify fit and demand directly. With a place type, the map searches that category in the city; otherwise it searches the product.</p>
    <p v-if="error" class="notification is-danger is-light mt-3" role="alert">{{ error }}</p>
    <div v-if="result" class="mt-4">
      <p class="is-size-7 mb-2"><strong>{{ result.places.length }} mapped places</strong> · {{ result.provider }} · Query: {{ result.query }} · {{ formatDate(result.collected_at) }}</p>
      <p v-if="mapWarning" class="notification is-warning is-light">Map background could not load. The markers and Google Maps links below are still available. <a :href="`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(result.query)}`" target="_blank" rel="noopener noreferrer">Open this search in Google Maps ↗</a></p>
      <p v-if="!result.places.length" class="mq-empty">No mappable listings returned. Try a different city or place type.</p>
      <div v-else class="places-grid">
        <div ref="mapElement" class="places-map" aria-label="Map of possible places"></div>
        <ol class="places-list" aria-label="Mapped places">
          <li v-for="(place, index) in result.places" :key="place.maps_url">
            <span class="places-number">{{ index + 1 }}</span>
            <div><strong>{{ place.name }}</strong><p>{{ place.category || 'Place' }}<span v-if="place.rating != null"> · ★ {{ place.rating }}<span v-if="place.reviews != null"> ({{ place.reviews }})</span></span></p><p>{{ place.address || 'Address unavailable' }}</p><a :href="place.maps_url" target="_blank" rel="noopener noreferrer">Open in Google Maps ↗</a></div>
          </li>
        </ol>
      </div>
      <p v-if="result.returned_count > result.places.length" class="is-size-7 mt-2">{{ result.returned_count - result.places.length }} listings could not be mapped or were duplicates.</p>
    </div>
  </section>
</template>

<script setup>
import { nextTick, onBeforeUnmount, ref } from 'vue'
import axios from 'axios'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

const props = defineProps({ initialProduct: { type: String, default: '' }, initialLocation: { type: String, default: '' }, showDiscoveryInputs: { type: Boolean, default: true } })
const product = ref('')
const location = ref('')
const placeType = ref('')
const country = ref('IN')
const result = ref(null)
const loading = ref(false)
const error = ref('')
const mapWarning = ref(false)
const mapElement = ref(null)
let map
const formatDate = value => value ? new Date(value).toLocaleString() : ''
const useDiscoveryInputs = () => { product.value = props.initialProduct || product.value; location.value = props.initialLocation || location.value }

async function search() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  mapWarning.value = false
  result.value = null
  if (map) { map.remove(); map = null }
  try {
    const { data } = await axios.post(`${import.meta.env.VITE_API_URL || '/api'}/product-places`, {
      product: product.value, location: location.value, place_type: placeType.value, country: country.value,
    })
    result.value = data
    if (!data.places.length) return
    await nextTick()
    map = L.map(mapElement.value, { scrollWheelZoom: false })
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
    }).on('tileerror', () => { mapWarning.value = true }).addTo(map)
    const bounds = []
    data.places.forEach((place, index) => {
      const point = [place.latitude, place.longitude]
      bounds.push(point)
      const icon = L.divIcon({ className: 'places-pin', html: String(index + 1), iconSize: [28, 28] })
      const tooltip = document.createElement('span')
      tooltip.textContent = place.name
      L.marker(point, { icon, title: place.name }).addTo(map).bindTooltip(tooltip)
    })
    map.fitBounds(bounds, { padding: [25, 25], maxZoom: 14 })
  } catch (err) {
    error.value = err.response?.data?.detail || 'Could not load places. Please retry.'
  } finally { loading.value = false }
}

// The fields stay editable and do not trigger a paid lookup automatically.
if (props.initialLocation) location.value = props.initialLocation
if (props.initialProduct) product.value = props.initialProduct
onBeforeUnmount(() => { if (map) map.remove() })
</script>

<style scoped>
.places-note { color: #c3cee0; }
.places-grid { display: grid; grid-template-columns: minmax(0, 1.2fr) minmax(240px, 1fr); gap: 1rem; }
.places-map { min-height: 380px; border-radius: 10px; z-index: 0; }
.places-list { list-style: none; margin: 0; padding: 0; max-height: 380px; overflow-y: auto; }
.places-list li { display: flex; gap: .7rem; padding: .65rem 0; border-bottom: 1px solid #34435f; font-size: .8rem; }
.places-list p { margin: .2rem 0; color: #bac7dd; }
.places-number { flex: 0 0 27px; height: 27px; background: #6462e9; color: #fff; border-radius: 50%; text-align: center; line-height: 27px; font-weight: 700; }
:deep(.places-pin) { border-radius: 50%; background: #5149d7; color: #fff; border: 2px solid white; text-align: center; font-weight: 700; line-height: 24px; box-shadow: 0 2px 5px #0008; }
@media (max-width: 768px) { .places-grid { grid-template-columns: 1fr; } .places-map { min-height: 300px; } }
</style>
