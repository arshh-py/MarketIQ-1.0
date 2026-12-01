<template>
  <div>
    <h1 class="title is-3 mb-1">Demand Zones</h1>
    <p class="subtitle is-6 has-text-grey mb-4">
      Find potential customers or product-related places using live Google Maps listings.
      A listing is a lead; product demand needs separate verification.
    </p>
    <ProductPlacesMap initial-location="Jaipur, India" :show-discovery-inputs="false" />
  </div>
</template>

<script setup>
import ProductPlacesMap from '../marketiq/ProductPlacesMap.vue'
</script>
