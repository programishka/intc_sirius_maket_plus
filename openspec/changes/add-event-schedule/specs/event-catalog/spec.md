# Spec Delta

## ADDED Requirements

### Requirement: Условия участия в подборке

API мероприятий SHALL включать в каждую карточку значения `audience`, `access`, `price_type`, `registration_deadline` и `registration_url` из каталога.

#### Scenario: Отсутствующие сведения

- **WHEN** у события отсутствуют срок и ссылка регистрации
- **THEN** API возвращает дату как null и ссылку как пустую строку, сохраняя поля и порядок прежней подборки.
