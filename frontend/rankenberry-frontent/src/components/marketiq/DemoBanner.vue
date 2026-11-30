<template>
  <div v-if="isDemo" class="mq-demo-banner">
    <div>
      <strong>DEMO MODE ACTIVE:</strong>
      <span class="ml-1">
        {{ message || 'Sample SERP / AI observations are clearly labelled and used because live API keys are not configured or DEMO_MODE=true.' }}
      </span>
    </div>
    <router-link to="/settings" class="button is-small is-warning is-light has-text-weight-semibold">
      Configure API Keys
    </router-link>
  </div>
</template>

<script setup>
defineProps({
  isDemo: { type: Boolean, default: false },
  message: { type: String, default: '' },
})
</script>
