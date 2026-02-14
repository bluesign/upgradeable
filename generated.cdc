access(all) contract MyContract {


    access(all) resource interface Module{

    }


// model

    access(all) resource UserInfoState {
        init() {}
    }

    access(all) attachment UserInfo_V1 for UserInfoState {
        access(all) var name: String
        access(all) var age: UInt64

        access(contract) init(name: String, age: UInt64) {
            self.name = name
            self.age = age
        }

        access(contract) fun setName(_ value: String) { self.name = value }
        access(contract) fun setAge(_ value: UInt64) { self.age = value }
    }

    access(all) attachment UserInfo_V2 for UserInfoState {
        access(all) var name: String
        access(all) var age: UInt64
        access(all) var email: String

        access(contract) init(name: String, age: UInt64, email: String) {
            self.name = name
            self.age = age
            self.email = email
        }

        access(contract) fun setName(_ value: String) { self.name = value }
        access(contract) fun setAge(_ value: UInt64) { self.age = value }
        access(contract) fun setEmail(_ value: String) { self.email = value }
    }

    access(all) attachment UserInfo_V3 for UserInfoState {
        access(all) var name: String
        access(all) var age: UInt64
        access(all) var email: String
        access(all) var verified: Bool

        access(contract) init(name: String, age: UInt64, email: String, verified: Bool) {
            self.name = name
            self.age = age
            self.email = email
            self.verified = verified
        }

        access(contract) fun setName(_ value: String) { self.name = value }
        access(contract) fun setAge(_ value: UInt64) { self.age = value }
        access(contract) fun setEmail(_ value: String) { self.email = value }
        access(contract) fun setVerified(_ value: Bool) { self.verified = value }
    }

    access(all) attachment UserInfo_V4 for UserInfoState {
        access(all) var name: String
        access(all) var age: UInt64
        access(all) var email: String
        access(all) var verified: Bool
        access(all) var vault: @FlowToken.Vault

        access(contract) init(name: String, age: UInt64, email: String, verified: Bool, vault: @FlowToken.Vault) {
            self.name = name
            self.age = age
            self.email = email
            self.verified = verified
            self.vault <- vault
        }

        access(contract) fun setName(_ value: String) { self.name = value }
        access(contract) fun setAge(_ value: UInt64) { self.age = value }
        access(contract) fun setEmail(_ value: String) { self.email = value }
        access(contract) fun setVerified(_ value: Bool) { self.verified = value }
        access(contract) fun setVault(_ value: @FlowToken.Vault): @FlowToken.Vault {
            let old <- self.vault <- value
            return <-old
        }
    }

    access(all) attachment UserInfoManager for UserInfoState {
        access(all) var version: UInt64

        access(contract) init(version: UInt64) {
            self.version = version
        }

        access(contract) fun setVersion(_ v: UInt64) {
            self.version = v
        }

        access(contract) fun migrate(_ s: @UserInfoState): @UserInfoState {

            switch(s[UserInfoManager]!.version){
                case 1:
                    let prev = s[UserInfo_V1]!
                    let name = prev.name
                    let age = prev.age
                    let r2 <- attach UserInfo_V2(name: name, age: age, email: "") to <-s
                    remove UserInfo_V1 from r2
                    r2[UserInfoManager]!.setVersion(2)
                    return <-self.migrate(<-r2)

                case 2:
                    let prev = s[UserInfo_V2]!
                    let name = prev.name
                    let age = prev.age
                    let email = prev.email
                    let r2 <- attach UserInfo_V3(name: name, age: age, email: email, verified: false) to <-s
                    remove UserInfo_V2 from r2
                    r2[UserInfoManager]!.setVersion(3)
                    return <-self.migrate(<-r2)

                case 3:
                    let prev = s[UserInfo_V3]!
                    let name = prev.name
                    let age = prev.age
                    let email = prev.email
                    let verified = prev.verified
                    let r2 <- attach UserInfo_V4(
                        name: name,
                        age: age,
                        email: email,
                        verified: verified,
                        vault: <-FlowToken.createEmptyVault(vaultType: Type<@FlowToken.Vault>())
                    ) to <-s
                    remove UserInfo_V3 from r2
                    r2[UserInfoManager]!.setVersion(4)
                    return <-self.migrate(<-r2)

                default:
                    return <-s

            }
        }
    }


// controller


    access(all) resource UserInfoModule: Module{
        access(all) var userinfo_state: @UserInfoState

        access(contract) fun userinfo_createState(name: String, age: UInt64, email: String, verified: Bool, vault: @FlowToken.Vault): @UserInfoState {
            var state  <- attach UserInfo_V4(name: name, age: age, email: email, verified: verified, vault: <-vault) to
                    <- attach UserInfoManager(version: 4) to
                    <- create UserInfoState()
            return <-state
        }

        access(all) init(name: String, age: UInt64, email: String, verified: Bool, vault: @FlowToken.Vault){
            self.userinfo_state <- self.userinfo_createState(name: name, age: age, email: email, verified: verified, vault: <-vault)
        }

        access(contract) fun data(): &UserInfo_V4 {
            if let data = self.userinfo_state[UserInfo_V4] {
                return data
            }
            let old <- self.userinfo_state <- create UserInfoState()
            let migrated <- old[UserInfoManager]!.migrate(<-old)
            let placeholder <- self.userinfo_state <- migrated
            destroy placeholder
            return self.userinfo_state[UserInfo_V4]!
        }


        // Typed getters
        access(all) fun name(): String {
            return self.data().name
        }

        access(all) fun age(): UInt64 {
            return self.data().age
        }

        access(all) fun email(): String {
            return self.data().email
        }

        access(all) fun verified(): Bool {
            return self.data().verified
        }

        access(all) fun vault(): &FlowToken.Vault {
            return self.data().vault
        }

        // Typed setters
        access(contract) fun set_name(_ value: String) {
            self.data().setName(value)
        }

        access(contract) fun set_age(_ value: UInt64) {
            self.data().setAge(value)
        }

        access(contract) fun set_email(_ value: String) {
            self.data().setEmail(value)
        }

        access(contract) fun set_verified(_ value: Bool) {
            self.data().setVerified(value)
        }

    }

    access(account) fun createUserInfoModule(name: String, age: UInt64, email: String, verified: Bool, vault: @FlowToken.Vault): @UserInfoModule{
    	return <- create UserInfoModule(name: name, age: age, email: email, verified: verified, vault: <-vault)
    }

// view

    access(all) resource interface UserInfoInterface {
        access(contract) var modules: @{ Type: {Module} }

        access(contract) fun userinfo_data(): &UserInfo_V4 {
            var me = ((&self.modules[Type<@UserInfoModule>()] as &{Module}?) as! &UserInfoModule)
            return me.data()
        }

        access(contract) fun userinfo(): &UserInfoModule{
            var me = ((&self.modules[Type<@UserInfoModule>()] as &{Module}?) as! &UserInfoModule)
        	return me
        }

    }


}
