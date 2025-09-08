import inspect
import json
import html2text
import requests
from bs4 import BeautifulSoup


def mydebug(*args, **kwargs):
    print(*args, **kwargs)


class GLPI:
    def __init__(self, url, app_token, user_token):
        self.__glpi_url = url
        self.__glpi_url_api = f'{self.__glpi_url}/apirest.php'
        self.__app_token = app_token
        self.__user_token = user_token
        self.__session_token = self.__init_session()
        self.__session = requests.Session()
        self.__session.headers = {
            'Content-Type': 'application/json',
            'Session-Token': self.__session_token,
            'App-Token': self.__app_token
        }

    def __init_session(self):
        headers = {
            'Content-Type': 'application/json',
            'App-Token': self.__app_token,
            'Authorization': f'user_token {self.__user_token}'
        }
        response = requests.get(f'{self.__glpi_url_api}/initSession', headers=headers, timeout=30)
        if response.status_code == 200:
            ret = response.json().get('session_token', None)
        else:
            mydebug(f'[!] Erro ao iniciar a sessão: {response.status_code}\n\t',
                    'glpi_connection.py::__GlpiConn::__init_session()')
            ret = None
        return ret
        
    def __endpoint(self, ep):
        """Generate the URL from ``endpoints``."""
        return f'{self.__glpi_url_api}/{ep}'

    def __check_status_code(self, status_code):
        if 200 <= status_code <= 299:
            stack = inspect.stack()
            # TODO: fazer notificação por email
            return True
        else:
            stack = inspect.stack()
            # TODO: fazer notificação por email
            mydebug(f'[!] {stack[1].function} :: status_code:', status_code)
            return False

    def close(self):
        headers = {
            'Content-Type': 'application/json',
            'App-Token': self.__app_token,
            'Session-Token': self.__session_token,
        }
        requests.get(f'{self.__glpi_url_api}/killSession', headers=headers, timeout=30)

    def get_url_from_ticketnum(self, ticket_num):
        return f'{self.__glpi_url}/front/ticket.form.php?id={ticket_num}'

    @staticmethod
    def create_payload(title, description, location_id, category_id):
        payload={
            "input": {
                "name": title,
                "content": description,
                "locations_id": location_id,
                "itilcategories_id": category_id
            }
        }
        return payload
    
    @staticmethod
    def check_payload(payload : dict):
        """Verifica se o payload contem todos os itens necessários para criar um chamado."""
        ret = True
        if isinstance(payload, dict) and 'input' in payload:
            if isinstance(payload['input'], dict):
                for key in ['name', 'content', 'locations_id', 'itilcategories_id']:
                    if key not in payload['input']:
                        ret = False
                        break
            else:
                ret = False
        else:
            ret = False
        
        return ret

    def create_ticket(self, payload):
        response = self.__session.post(
            self.__endpoint('Ticket'), 
            data=json.dumps(payload)
        )
        if self.__check_status_code(response.status_code):
            ret = response.json()
        else:
            mydebug(f'[!] Erro ao criar o chamado: {response.status_code}\n\t',
                    'glpi_connection.py::__GlpiConn::create_ticket()')
            mydebug(response.text)
            ret = None
        return ret

    def define_actor_requester(self, ticket_id, requester_id):
        payload = {
            "input": {
                "tickets_id": ticket_id,
                "users_id": requester_id,
                "type": 1  # Tipo 1 é Requerente (requester)
            }
        }
        response = self.__session.post(self.__endpoint('Ticket_User'), data=json.dumps(payload))
        if self.__check_status_code(response.status_code):
            mydebug(f'Requerente {requester_id} adicionado ao chamado {ticket_id}')
            ret = response.text
        else:
            mydebug(f'[!] Erro ao adicionar requerente: {response.status_code}\n\t',
                    'glpi_connection.py::__GlpiConn::define_actor_requester()')
            ret = None
        return ret
    
    def define_actor_group(self, ticket_id, group_id):
        payload = {
            "input": {
                "tickets_id": ticket_id,
                "groups_id": group_id,
                "type": 3  # Tipo 3 é para Atribuido (group)
            }
        }
        response = self.__session.post(self.__endpoint('Ticket_User'), data=json.dumps(payload))
        if self.__check_status_code(response.status_code):
            mydebug(f'Grupo {group_id} atribuído ao chamado {ticket_id}')
            ret = response.text
        else:
            mydebug(f'[!] Erro ao atribuir grupo: {response.status_code}\n\t',
                    'glpi_connection.py::__GlpiConn::define_actor_group()')
            ret = None
        return ret

    def search_users_by_email(self, email):
        params = {
            'criteria[0][field]': '5',  # campo email
            'criteria[0][searchtype]': 'contains',
            'criteria[0][value]': email,
            'forcedisplay[1]': '1',  # Nome
            'forcedisplay[0]': '2',  # ID
            'forcedisplay[2]': '9',  # Primeiro Nome (firstname)
            'forcedisplay[3]': '34'  # Último nome (realname)
        }
        response = self.__session.get(self.__endpoint('search/User'), params=params)
        if self.__check_status_code(response.status_code):
            ret = response.json()
        else:
            mydebug(f'[!] Erro ao listar usuários: {response.status_code}\n\t',
                    'glpi_connection.py::__GlpiConn::search_users_by_email()')
            # mydebug(response.text)
            ret = None
        return ret
    
    def __get_filtered_knowbaseItem(self):
        response = self.__session.get(self.__endpoint('KnowbaseItem_KnowbaseItemCategory'))
        if self.__check_status_code(response.status_code):
            filtered_item = {}
            for item in response.json():
                category_id = item["knowbaseitemcategories_id"]
                if category_id >= 7:
                    try:
                        category = self.__session.get(self.__endpoint(f'KnowbaseItemCategory/{category_id}')).json()
                        category_inf = {
                            'completename': category['completename'],
                            'comment': category ['comment']
                        }
                    except:
                        category_inf = {}
                    filtered_item[item["knowbaseitems_id"]] = category_inf
            return filtered_item
        else:
            mydebug(f'[!] Erro ao obter dados de KnowbaseItem_KnowbaseItemCategory: {response.status_code}\n\t',
                    'glpi_connection.py::GlpiConn::__get_filtered_knowbaseItem()')
            return None
    
    def get_knowledge_base(self):
        mydebug('[get_knowledge_base-1] Obtendo base de conhecimento.')
        # Fazer a solicitação GET para obter os itens da base de conhecimento
        response = self.__session.get(self.__endpoint('KnowbaseItem'))
        mydebug('[get_knowledge_base-2] Base de conhecimento obtida.')
        converter = html2text.HTML2Text()
        converter.ignore_links = False  # Preserva links, se existirem

        if self.__check_status_code(response.status_code):
            json_data = response.json()
            json_data_summary = []
            mydebug('[get_knowledge_base-3] Obtendo itens das categorias permitidas.')
            white_list = self.__get_filtered_knowbaseItem()
            mydebug('[get_knowledge_base-4] Itens obtidos.')
            for i in json_data:
                if i['id'] in white_list:
                    html_input = BeautifulSoup(i['answer'], "html.parser").get_text()
                    if html_input.strip().startswith("<"):
                        html_input = converter.handle(html_input)
                    json_data_summary.append({
                        'id': i['id'],
                        'title': i['name'],
                        'content': html_input,
                        'category': white_list[i['id']],
                    })
            return json_data_summary
        else:
            mydebug(f'[!] Erro ao obter dados da base de conhecimento: {response.status_code}\n\t',
                    'glpi_connection.py::GlpiConn::get_knowledge_base()')
            return None

    def get_knowbaseItem_by_category(self):
        response = self.__session.get(self.__endpoint('KnowbaseItem_KnowbaseItemCategory?range=0-1000'))
        if self.__check_status_code(response.status_code):
            category_list = {}
            for item in response.json():
                category_id = item["knowbaseitemcategories_id"]
                if category_id >= 7:
                    category_response = self.__session.get(self.__endpoint(f'KnowbaseItemCategory/{category_id}'))
                    if self.__check_status_code(category_response.status_code):
                        category = category_response.json()
                        items = []
                        if category_id in category_list:
                            items = category_list[category_id]['items']
                        items.append(item["knowbaseitems_id"])
                        category_list[category_id] = {
                            'completename': category['completename'],
                            'comment': category['comment'],
                            'items': items
                        }
                    else:
                        mydebug(f'[!] Erro ao obter categoria {category_id}: status {category_response.status_code}\n\t',
                                'glpi_connection.py::GlpiConn::get_knowbaseItem_by_category()')
                        # Opcional: continuar ou interromper o processamento
            return category_list
        else:
            mydebug(f'[!] Erro ao obter dados de KnowbaseItem_KnowbaseItemCategory: {response.status_code}\n\t',
                    'glpi_connection.py::GlpiConn::get_knowbaseItem_by_category()')
            return None
        
    def get_knowledge_base_by_id_list(self, id_list):
        converter = html2text.HTML2Text()
        converter.ignore_links = False  # Preserva links, se existirem

        json_data_summary = []
        for item in id_list:
            response = self.__session.get(self.__endpoint(f'KnowbaseItem/{item}'))

            if self.__check_status_code(response.status_code):
                json_data = response.json()
                html_input = BeautifulSoup(json_data['answer'], "html.parser").get_text()
                if html_input.strip().startswith("<"):
                    html_input = converter.handle(html_input)
                json_data_summary.append({
                    'title': json_data['name'],
                    'content': html_input,
                })
            else:
                # TODO: adicionar depuração e notificação
                mydebug(f'[!] Erro ao obter item {item} na função "get_knowledge_base_by_id_list": {response.status_code}\n\t',
                        'glpi_connection.py::GlpiConn::get_knowledge_base_by_id_list()')
        return json_data_summary
        
    def list_knowledge_base_categories(self):
        # Fazer a solicitação GET para obter as categorias
        response = self.__session.get(self.__endpoint('KnowbaseItemCategory'))

        if self.__check_status_code(response.status_code):
            return response.json()
        else:
            mydebug(f'[!] Erro ao listar categorias da base de conhecimento: {response.status_code}\n\t',
                    'glpi_connection.py::GlpiConn::list_knowledge_base_categories()')
            # mydebug(response.text)
            return None
        
    def list_knowledge_search(self):
        # Critérios de busca
        params = {
            'criteria[0][field]': 'knowbaseitemcategories_id',
            'criteria[0][searchtype]': 'equals',
            'criteria[0][value]': '1',
            'forcedisplay[1]': '1',  # Nome
            'forcedisplay[0]': '2',  # ID
            'forcedisplay[2]': '18'  # Categoria
        }

        response = self.__session.get(self.__endpoint('search/KnowbaseItem'), params=params)

        if self.__check_status_code(response.status_code):
            return response.json()
        else:
            mydebug(f'[!] Erro ao buscar categorias da base de conhecimento: {response.status_code}\n\t',
                    'glpi_connection.py::GlpiConn::list_knowledge_search()')
            # mydebug(response.text)
            return None

    def get_ticket_by_number(self, ticket_id):
        # Fazer a solicitação GET para obter o chamado
        response = self.__session.get(self.__endpoint(f'Ticket/{ticket_id}'))

        if self.__check_status_code(response.status_code):
            # Chamado obtido com sucesso
            return response.json()
        else:
            # Erro ao obter o chamado
            return response.text
 
    def list_search_options(self, item='Ticket'):
        response = self.__session.get(self.__endpoint(f'listSearchOptions/{item}'))
        if self.__check_status_code(response.status_code):
            return response.json()
        else:
            mydebug(f'[!] Erro ao obter as opções de pesquisa: {response.status_code}\n\t',
                    'glpi_connection.py::GlpiConn::list_search_options()')
            return None


    def get_ticket(self):
        # Fazer a solicitação GET para obter o chamado
        response = self.__session.get(self.__endpoint('Ticket'))

        if self.__check_status_code(response.status_code):
            # Chamado obtido com sucesso
            return response.json()
        else:
            # Erro ao obter o chamado
            mydebug('Erro ao obter os chamados.')
            return response.text

    def get_ticket_follow_up(self, ticket_id):
        # Fazer a solicitação GET para obter o chamado
        response = self.__session.get(self.__endpoint(f'Ticket/{ticket_id}/TicketFollowup'))

        if self.__check_status_code(response.status_code):
            # Chamado obtido com sucesso
            return response.json()
        else:
            # Erro ao obter o chamado
            return response.text

    def search_tickets(self, search_term, search_field='name', limit=10):
        payload = {
            "input": {
                "search": search_term,
                "field": search_field,
                "limit": limit
            }
        }
        response = self.__session.get(self.__endpoint('Ticket/search'), data=json.dumps(payload))
        if self.__check_status_code(response.status_code):
            return response.json()
        else:
            mydebug(f'[!] Erro ao pesquisar chamados: {response.status_code}')
            return None

    def get_location_options(self):
        # Fazer a solicitação GET para obter as opções
        response = self.__session.get(self.__endpoint('Location'))

        if self.__check_status_code(response.status_code):
            return response.json()
        else:
            mydebug(f'[!] Erro ao obter opções de localização: {response.status_code}')
            mydebug(response.text)
            return None

    def get_assigned_users(self):
        # Fazer a solicitação GET para obter os usuários
        response = self.__session.get(self.__endpoint('User'))

        if self.__check_status_code(response.status_code):
            return response.json()
        else:
            mydebug(f'[!] Erro ao obter usuários: {response.status_code}')
            # mydebug(response.text)
            return response.text

    def get_groups(self):
        # Fazer a solicitação GET para obter os grupos
        response = self.__session.get(self.__endpoint('Group'))

        if self.__check_status_code(response.status_code):
            return response.json()
        else:
            mydebug(f'[!] Erro ao obter grupos: {response.status_code}')
            mydebug(response.text)
            return None

    def get_categories(self):
        # Fazer a solicitação GET para obter as categorias
        response = self.__session.get(self.__endpoint('ITILCategory'))

        if self.__check_status_code(response.status_code):
            return response.json()
        else:
            mydebug(f'[!] Erro ao listar categorias: {response.status_code}')
            return response.text
    
    def list_users(self):
        # Fazer a solicitação GET para obter a lista de usuários
        response = self.__session.get(self.__endpoint('User'))

        if self.__check_status_code(response.status_code):
            return response.json()
        else:
            mydebug(f'[!] Erro ao listar usuários: {response.status_code}')
            mydebug(response.text)
            return None




import os
if __name__ == '__main__':
    url = 'https://my.org/servicedesk'
    app_token = os.environ.get('GLPI_APP_TOKEN')
    user_token = os.environ.get('GLPI_USER_TOKEN')

    glpi = GLPI(
        url=url,
        app_token=app_token, 
        user_token=user_token
    )

    # Get ticket information
    ticket_num = 63185
    res = glpi.get_ticket_follow_up(ticket_num)

    print(res)
