<script setup lang="ts">
import { ref } from 'vue'
import Button from 'primevue/button'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import Select from 'primevue/select'
import Textarea from 'primevue/textarea'
import { getErrorMessage } from '../services/errors'
import { useEmailsStore } from '../stores/emails'
import { useToastStore } from '../stores/toast'
import type { ReplyStyle } from '../types/email'

const props = defineProps<{ emailId: string; subject: string }>()
const emit = defineEmits<{ sent: [] }>()

const emails = useEmailsStore()
const toast = useToastStore()

const toneOptions = [
  { value: 'formal', label: 'Formal' },
  { value: 'neutral', label: 'Neutral' },
  { value: 'friendly', label: 'Friendly' },
]
const style = ref<ReplyStyle>('formal')
const text = ref('')
const subjectText = ref(props.subject.toLowerCase().startsWith('re:') ? props.subject : `Re: ${props.subject}`.trim())
const busy = ref<'' | 'generate' | 'draft' | 'send'>('')
const confirmVisible = ref(false)

async function run(kind: 'generate' | 'draft' | 'send', action: () => Promise<unknown>, done?: string) {
  busy.value = kind
  try {
    await action()
    if (done) toast.push(done)
    return true
  } catch (e) {
    toast.push(getErrorMessage(e, 'Something went wrong. Try again.'), 'error')
    return false
  } finally {
    busy.value = ''
  }
}

function generate() {
  run('generate', async () => {
    text.value = await emails.generateReply(props.emailId, style.value)
  })
}

function saveDraft() {
  run('draft', () => emails.saveDraft(props.emailId, text.value, subjectText.value.trim()), 'Draft saved to Gmail.')
}

async function send() {
  confirmVisible.value = false
  if (await run('send', () => emails.sendReply(props.emailId, text.value, subjectText.value.trim()), 'Reply sent.')) {
    text.value = ''
    emit('sent')
  }
}
</script>

<template>
  <form class="space-y-3 rounded-card bg-paper-2 p-4" @submit.prevent>
    <div class="flex flex-wrap items-center justify-between gap-3">
      <h2 class="text-base font-semibold text-ink">Reply</h2>
      <div class="flex items-center gap-2">
        <label for="case-reply-style" class="text-sm text-ink-2">Tone</label>
        <Select v-model="style" input-id="case-reply-style" :options="toneOptions" option-label="label" option-value="value" />
        <Button
          :label="text ? 'Regenerate' : 'Generate'"
          severity="secondary"
          variant="outlined"
          :loading="busy === 'generate'"
          :disabled="!!busy"
          @click="generate"
        />
      </div>
    </div>
    <div class="flex items-center gap-2 text-sm">
      <label for="case-reply-subject" class="w-14 shrink-0 text-muted">Subject</label>
      <InputText id="case-reply-subject" v-model="subjectText" maxlength="500" autocomplete="off" fluid />
    </div>
    <Textarea v-model="text" rows="10" maxlength="4000" fluid aria-label="Reply text" placeholder="Write your reply or generate one with AI…" />
    <p class="text-xs text-muted">
      The draft uses the case details and earlier correspondence. Check it before sending: it must not promise an outcome the team has not decided.
    </p>
    <div class="flex justify-end gap-2">
      <Button label="Save draft" severity="secondary" variant="outlined" :loading="busy === 'draft'" :disabled="!!busy || !text.trim()" @click="saveDraft" />
      <Button label="Send" :loading="busy === 'send'" :disabled="!!busy || !text.trim()" @click="confirmVisible = true" />
    </div>

    <Dialog v-model:visible="confirmVisible" modal header="Send this reply?" :style="{ width: '28rem' }" dismissable-mask>
      <p class="text-sm text-ink-2">Subject: {{ subjectText }}. Sent emails cannot be recalled.</p>
      <p class="mt-3 max-h-48 overflow-auto whitespace-pre-wrap rounded-2xl bg-paper-2 p-3 text-sm [overflow-wrap:anywhere]">{{ text }}</p>
      <div class="mt-4 flex justify-end gap-2">
        <Button label="Cancel" severity="secondary" variant="outlined" @click="confirmVisible = false" />
        <Button label="Send reply" @click="send" />
      </div>
    </Dialog>
  </form>
</template>
