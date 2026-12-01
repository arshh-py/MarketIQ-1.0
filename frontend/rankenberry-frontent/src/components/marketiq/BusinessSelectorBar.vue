<template>
  <div class="mq-card mb-4">
    <div class="columns is-vcentered is-multiline">
      <div class="column is-6">
        <div class="is-flex is-align-items-center" style="gap: 0.75rem; flex-wrap: wrap;">
          <h2 class="title is-4 mb-0">{{ business?.name || 'Select a Business' }}</h2>
          <span v-if="business" class="mq-badge" :class="business.is_demo ? 'mq-badge-demo' : 'mq-badge-live'">
            {{ business.is_demo ? 'DEMO DATA' : (business.is_manual ? 'MANUAL ENTRY' : 'LIVE SEARCH CANDIDATE') }}
          </span>
          <span v-if="business" class="mq-badge mq-badge-info">
            {{ business.industry_name }} · {{ business.location_name }}
          </span>
        </div>
        <p v-if="business?.website_url" class="is-size-7 has-text-grey mt-1">
          Website:
          <a :href="business.website_url" target="_blank" rel="noopener noreferrer">{{ business.website_url }}</a>
          · Source: {{ business.data_source_name || 'SERP' }}
          · Updated: {{ formatDate(business.last_collected_at) }}
        </p>
      </div>
      <div class="column is-6">
        <div class="field is-grouped is-justify-content-flex-end">
          <div class="control is-expanded">
            <div class="select is-fullwidth is-small">
              <select :value="selectedId" @change="onSelect($event.target.value)">
                <option value="">Switch business...</option>
                <option v-for="b in businesses" :key="b.id" :value="b.id">
                  {{ b.name }} ({{ b.city }} · {{ b.industry_name }})
                </option>
              </select>
            </div>
          </div>
          <div class="control">
            <router-link to="/discover" class="button is-small is-primary is-light">
              + Discover More
            </router-link>
          </div>
        </div>
      </div>
    </div>

    <div v-if="selectedId" class="mq-layer-tabs mt-3 mb-0">
      <router-link :to="`/businesses/${selectedId}`" class="mq-layer-tab" exact-active-class="is-active">
        Business Profile
      </router-link>
      <router-link :to="`/businesses/${selectedId}/basic`" class="mq-layer-tab" active-class="is-active">
        Layer 1: Basic Analytics
      </router-link>
      <router-link :to="`/businesses/${selectedId}/statistical`" class="mq-layer-tab" active-class="is-active">
        Layer 2: Statistical Analytics
      </router-link>
      <router-link :to="`/businesses/${selectedId}/ai`" class="mq-layer-tab" active-class="is-active">
        Layer 3: AI Intelligence
      </router-link>
      <router-link :to="`/businesses/${selectedId}/research`" class="mq-layer-tab" active-class="is-active">
        Layer 4: Research-Backed
      </router-link>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'

const props = defineProps({
  business: { type: Object, default: null },
  businesses: { type: Array, default: () => [] },
  layerRoute: { type: String, default: '' },
})

const router = useRouter()
const selectedId = computed(() => props.business?.id || '')

const onSelect = (id) => {
  if (!id) return
  if (props.layerRoute) {
    router.push(`/businesses/${id}/${props.layerRoute}`)
  } else {
    router.push(`/businesses/${id}`)
  }
}

const formatDate = (val) => {
  if (!val) return 'N/A'
  return new Date(val).toLocaleString()
}
</script>
