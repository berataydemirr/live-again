"use client"

import { useState } from "react"
import { IconEdit, IconPlus, IconSparkles } from "@tabler/icons-react"

import { EMPTY_PERSON, PersonForm } from "@/components/panels/person-form"
import { MistPanel } from "@/components/sky/mist-panel"
import type { Person, PersonIn } from "@/lib/api/client"
import { Button } from "@workspace/ui/components/button"
import { Input } from "@workspace/ui/components/input"

export function NewMemoryPanel({
  persons,
  person,
  form,
  relText,
  onSelectPerson,
  onNewPerson,
  onChangeForm,
  onChangeRelText,
  onSavePerson,
  onCreateMemory,
  onClose,
}: {
  persons: Person[]
  person?: Person
  form: PersonIn
  relText: string
  onSelectPerson: (p: Person) => void
  onNewPerson: () => void
  onChangeForm: (next: PersonIn) => void
  onChangeRelText: (next: string) => void
  onSavePerson: () => Promise<void>
  onCreateMemory: (title: string) => Promise<void>
  onClose: () => void
}) {
  const [title, setTitle] = useState("")
  const [editingPerson, setEditingPerson] = useState(persons.length === 0)
  const [creating, setCreating] = useState(false)

  const handleSave = async () => {
    await onSavePerson()
    setEditingPerson(false)
  }

  const handleCreate = async () => {
    if (!person || creating) return
    setCreating(true)
    try {
      await onCreateMemory(title.trim())
    } finally {
      setCreating(false)
    }
  }

  return (
    <MistPanel
      title="Yeni anı yarat"
      subtitle="Kişiyi seç ya da ekle, anına bir başlık koy."
      onClose={onClose}
    >
      <div className="flex flex-col gap-5">
        <div className="flex flex-col gap-2.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
              1. Kişi
            </span>
            {person && !editingPerson && (
              <button
                type="button"
                onClick={() => setEditingPerson(true)}
                className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
              >
                <IconEdit className="size-3.5" />
                Düzenle
              </button>
            )}
          </div>

          <div className="flex flex-wrap gap-1.5">
            {persons.map((p) => (
              <Button
                key={p.id}
                size="sm"
                variant={
                  p.id === person?.id && !editingPerson ? "default" : "outline"
                }
                onClick={() => {
                  onSelectPerson(p)
                  setEditingPerson(false)
                }}
                className="rounded-full"
              >
                {p.display_name}
              </Button>
            ))}
            <Button
              size="sm"
              variant="ghost"
              className="rounded-full"
              onClick={() => {
                onNewPerson()
                onChangeForm(EMPTY_PERSON)
                onChangeRelText("")
                setEditingPerson(true)
              }}
            >
              <IconPlus className="mr-1 size-3.5" />
              Yeni kişi
            </Button>
          </div>

          {(editingPerson || !person) && (
            <PersonForm
              form={form}
              relText={relText}
              onChangeForm={onChangeForm}
              onChangeRelText={onChangeRelText}
              onSave={handleSave}
              savingLabel={person ? "Kişiyi güncelle" : "Kişiyi kaydet"}
            />
          )}
        </div>

        <div className="flex flex-col gap-2.5">
          <span className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
            2. Başlık
          </span>
          <Input
            placeholder="Anınıza başlık koyun, ör. Boğaziçi Üniversitesi, Güney Kampüs, 1979"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && person) {
                void handleCreate()
              }
            }}
          />
          <Button
            disabled={!person || creating}
            onClick={handleCreate}
            className="w-full rounded-full"
          >
            <IconSparkles className="mr-1.5 size-4" />
            {creating ? "Oluşturuluyor…" : "Anıyı oluştur"}
          </Button>
          {!person && (
            <p className="text-xs text-muted-foreground">
              Devam etmek için önce bir kişi seçin ya da ekleyin.
            </p>
          )}
        </div>
      </div>
    </MistPanel>
  )
}
